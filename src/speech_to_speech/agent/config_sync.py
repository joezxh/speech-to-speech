"""目标配置落地：拉取 → 原子替换（yaml + .env）→ 按 effect 分段并行执行 → 回报 → 确认。

effect 分流（真源是 agent/param_effects.py：catalog 149 键 → hot/restart/container；
agent.yaml 的可选 `effects:` 映射可覆盖个别键）：
- hot      → 分两通道立即下发，不中断语音：
  - 会话协议字段 → /internal/sessions/update
  - blocks.{stage}.settings.{field}（引擎字段名）→ /internal/config/patch（P0 handler 热更）
- restart  → supervisor XML-RPC 重启 pipeline（重读落盘后的新 YAML 生效）
- container → 只更新声明，运维按 compose 流程处理（如实告警）

分段并行：一批改动里 hot 与 restart 桶**全部执行**，互不跳过——hot 键先即时生效，
随后 restart 重启重读 YAML（其中也含 hot 键的新值），语义一致。

2026-12-17：console 下发物除 `yaml_text` 外还带 `env_text`（env 绑定参数：API_KEY /
BASE_URL 等，全文），agent 原子替换目标 `.env`。`.env` 变更需重建容器才生效，
本模块如实告警而不把它算作「已生效」。
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import tempfile
import xmlrpc.client
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from loguru import logger

from speech_to_speech.agent.client import AgentClient
from speech_to_speech.agent.collectors import pipeline_port
from speech_to_speech.agent.param_effects import (
    PARAM_EFFECTS,
    split_catalog_key,
    validate_stage_patch,
)
from speech_to_speech.agent.settings import AgentSettings
from speech_to_speech.unified_settings import get_settings

CALL_TIMEOUT = 60.0

# hot 参数 → 会话字段：只有明确是「会话字段」的键才下发到
# /internal/sessions/update。模型路径、端口这类键不属于会话配置，硬塞进去
# 会被 session.update 的 schema 直接拒绝。
SESSION_HOT_FIELDS = frozenset(
    {
        "instructions",
        "voice",
        "modalities",
        "temperature",
        "max_response_output_tokens",
        "turn_detection",
        "input_audio_format",
        "output_audio_format",
        "input_audio_transcription",
        "truncation",
        "response_format",
        "tool_choice",
        "include",
    }
)

#: /internal/config/patch 接受的 stage 名（handler 角色）。
HANDLER_STAGES = ("stt", "vad", "llm", "tts")


def hot_session_payload(values: dict) -> tuple[dict, list[str]]:
    """把 hot 参数切成 (会话字段字典, 无法映射的键)。

    无法映射的键不是错误——它们可能本来就是「改了要重启」的参数，只是被
    声明成了 hot；调用方会记一条日志，而不是假装已经生效。
    """

    session: dict = {}
    unmapped: list[str] = []
    for key, value in values.items():
        field = str(key).rsplit(".", 1)[-1]
        if field in SESSION_HOT_FIELDS:
            session[field] = value
        else:
            unmapped.append(str(key))
    return session, unmapped


def split_hot_values(values: dict[str, Any]) -> tuple[dict[str, Any], dict[str, dict[str, Any]], list[str]]:
    """catalog hot 键值分两通道。

    返回 (session_fields, stage_patches, unmapped)：
    - session_fields：末段是会话协议字段（SESSION_HOT_FIELDS），走 sessions/update
    - stage_patches：blocks.{stage}.settings.{field} → {stage: {field: value}}，
      走 /internal/config/patch（catalog blocks 段键末段就是引擎字段名）
    - unmapped：两者都不是的键（应只出现在 effects 覆盖映射把非 hot 键标成
      hot 的误配置场景）
    """
    session: dict[str, Any] = {}
    patches: dict[str, dict[str, Any]] = {}
    unmapped: list[str] = []
    for key, value in values.items():
        text = str(key)
        stage, catalog_field = split_catalog_key(text)
        if stage in HANDLER_STAGES and catalog_field:
            patches.setdefault(stage, {})[catalog_field] = value
        elif text.rsplit(".", 1)[-1] in SESSION_HOT_FIELDS:
            session[text.rsplit(".", 1)[-1]] = value
        else:
            unmapped.append(text)
    return session, patches, unmapped


def _lookup_dotted(document: object, dotted_key: str) -> object | None:
    """按 ``a.b.c`` 取嵌套 YAML 里的值；取不到返回 None。"""

    current = document
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def values_for_keys(yaml_text: str, keys: Iterable[str]) -> dict[str, str]:
    """从渲染好的配置 YAML 里取出指定参数键的**实际值**。

    ``effects`` 只说明「这个键该走哪条生效链路」，值本身在 console 渲染出来
    的 YAML 里。回报给 console 的必须是值（漂移判定靠它），不是效果名。
    """

    wanted = list(keys)
    if not wanted:
        return {}
    try:
        document = yaml.safe_load(yaml_text) or {}
    except Exception:  # noqa: BLE001 - YAML 坏了不该让整轮同步失败
        logger.warning("rendered config yaml could not be parsed; no hot values extracted")
        return {}
    values: dict[str, str] = {}
    for key in wanted:
        value = _lookup_dotted(document, key)
        if value is None:
            continue
        if isinstance(value, (dict, list)):
            values[key] = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            values[key] = str(value)
    return values


def declared_effects(settings: AgentSettings) -> dict[str, str]:
    """agent.yaml 的 `effects: {<param_key>: hot|start|container}`；缺文件返回空。"""
    declaration = Path(settings.declaration_file)
    if not declaration.is_file():
        return {}
    try:
        import yaml  # noqa: PLC0415 - pipeline 镜像自带

        payload = yaml.safe_load(declaration.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - 声明文件坏了就全按 container
        return {}
    effects = payload.get("effects") if isinstance(payload, dict) else None
    return dict(effects) if isinstance(effects, dict) else {}


def apply_text_atomically(target: str, text: str) -> None:
    """临时文件 + 原子替换：半写文件永远不会成为 pipeline 的启动配置。"""
    destination = Path(target)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=destination.parent, delete=False
    )
    try:
        with handle:
            handle.write(text)
        os.replace(handle.name, destination)
    except BaseException:
        try:
            os.unlink(handle.name)
        except OSError:
            pass
        raise


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._path)
        self.sock = sock


def restart_pipeline(settings: AgentSettings) -> None:
    """supervisor XML-RPC 重启 pipeline——与 console restart_runner 同一套机制。"""
    path = settings.supervisor_socket
    if not os.path.exists(path):
        raise RuntimeError(f"supervisor socket {path} does not exist")

    class _Transport(xmlrpc.client.Transport):
        def make_connection(self, host):  # noqa: ANN001,ANN202
            return _UnixHTTPConnection(path, CALL_TIMEOUT)

    proxy = xmlrpc.client.ServerProxy(
        "http://localhost", transport=_Transport(), allow_none=True
    )
    proxy.supervisor.stopProgram(settings.supervisor_program)
    proxy.supervisor.startProgram(settings.supervisor_program, True)


def apply_session_patch(
    settings: AgentSettings,
    session: dict,
    scope: str = "all",
    target: object = None,
) -> dict:
    """把 console 下发来的 session patch 交给本机 pipeline 的既有端点。

    这里仍是唯一写入点：agent 不重新实现会话字段校验和语言检查。
    """
    host = get_settings().get_str("runtime.agent.pipeline_host", "127.0.0.1").strip() or "127.0.0.1"
    port = int(get_settings().get_str("runtime.agent.pipeline_port", "0").strip() or 0) or pipeline_port(settings)
    token = get_settings().get_str("integrations.internal.token", "").strip()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = {"scope": scope, "target": target, "session": session}
    connection = http.client.HTTPConnection(host, port, timeout=CALL_TIMEOUT)
    try:
        connection.request(
            "POST", "/internal/sessions/update", body=json.dumps(payload), headers=headers
        )
        response = connection.getresponse()
        body = response.read().decode("utf-8", errors="replace")
        if response.status >= 400:
            raise RuntimeError(f"/internal/sessions/update returned {response.status}: {body[:200]}")
    finally:
        connection.close()
    try:
        parsed = json.loads(body) if body else {}
    except ValueError:
        parsed = {}
    return parsed if isinstance(parsed, dict) else {}


def hot_update(settings: AgentSettings, values: dict) -> None:
    """会话协议字段下发到本机 pipeline 的既有会话更新端点。

    端点是 fail-closed 的：必须带 `S2S_INTERNAL_TOKEN` 的 Bearer 头，否则一律
    401/503。端口也不再硬编码——服务可能跑在非 8765 上。
    """
    host, port, headers = _pipeline_endpoint(settings)

    session, unmapped = hot_session_payload(values)
    if unmapped:
        logger.warning(
            "hot params are not session fields and were not pushed to live sessions: {}",
            ", ".join(sorted(unmapped)),
        )

    payload = {"scope": "all", "target": None, "session": session}
    connection = http.client.HTTPConnection(host, port, timeout=CALL_TIMEOUT)
    try:
        connection.request(
            "POST",
            "/internal/sessions/update",
            body=json.dumps(payload),
            headers=headers,
        )
        response = connection.getresponse()
        if response.status >= 400:
            raise RuntimeError(f"/internal/sessions/update returned {response.status}")
    finally:
        connection.close()


def _pipeline_endpoint(settings: AgentSettings) -> tuple[str, int, dict[str, str]]:
    """本机 pipeline 的 host/port 与鉴权头（fail-closed：必须带 internal token）。"""
    host = get_settings().get_str("runtime.agent.pipeline_host", "127.0.0.1").strip() or "127.0.0.1"
    port = int(get_settings().get_str("runtime.agent.pipeline_port", "0").strip() or 0) or pipeline_port(settings)
    headers = {"Content-Type": "application/json"}
    token = get_settings().get_str("integrations.internal.token", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return host, port, headers


def _coerce_stage_value(stage: str, field: str, value: Any) -> tuple[Any, str | None]:
    """按 FIELD_SPECS 把字符串值归一回原生类型（values_for_keys 提取形态）。

    返回 (值, 错误)。错误非 None 表示无法转换，调用方计入 rejected。
    """
    spec = FIELD_SPECS.get(stage, {}).get(field)
    if spec is None or not isinstance(value, str):
        return value, None
    kind = spec["type"]
    text = value.strip()
    if kind == "bool":
        if text.lower() in ("true", "1", "yes", "on"):
            return True, None
        if text.lower() in ("false", "0", "no", "off"):
            return False, None
        return value, f"cannot parse {text!r} as bool"
    if kind in ("int", "float"):
        try:
            number = float(text)
        except ValueError:
            return value, f"cannot parse {text!r} as number"
        return (int(number) if kind == "int" else number), None
    return value, None


def push_handler_patches(
    settings: AgentSettings, stage_patches: dict[str, dict[str, Any]]
) -> tuple[list[str], list[tuple[str, str]]]:
    """把 blocks.{stage}.settings.{field} 热更键下发到 P0 /internal/config/patch。

    发送前按 param_effects.validate_stage_patch 做 stage 级类型校验，非法值
    拒绝进 payload 并计入 rejected（不阻塞其它字段）。返回 (applied, rejected)。
    """
    applied: list[str] = []
    rejected: list[tuple[str, str]] = []
    host, port, headers = _pipeline_endpoint(settings)
    for stage, patch in stage_patches.items():
        valid, bad = validate_stage_patch(stage, patch)
        rejected.extend((f"blocks.{stage}.settings.{key}", reason) for key, reason in bad)
        if not valid:
            continue
        # values_for_keys 的提取形态是字符串（回报需要）；发送给 handler 前按
        # FIELD_SPECS 归一回原生类型（float/int/bool），转换失败计入 rejected。
        coerced: dict[str, Any] = {}
        for key, value in valid.items():
            converted, error = _coerce_stage_value(stage, key, value)
            if error is not None:
                rejected.append((f"blocks.{stage}.settings.{key}", error))
            else:
                coerced[key] = converted
        if not coerced:
            continue
        payload = {"stage": stage, "unit_index": None, "patch": coerced}
        connection = http.client.HTTPConnection(host, port, timeout=CALL_TIMEOUT)
        try:
            connection.request(
                "POST", "/internal/config/patch", body=json.dumps(payload), headers=headers
            )
            response = connection.getresponse()
            body = response.read().decode("utf-8", errors="replace")
            if response.status >= 400:
                raise RuntimeError(f"/internal/config/patch returned {response.status}: {body[:200]}")
            results = (json.loads(body) or {}).get("results") or []
        except Exception as exc:  # noqa: BLE001 - 单 stage 失败不影响其它 stage
            logger.warning("handler patch push failed for stage {}: {}", stage, exc)
            rejected.extend((f"blocks.{stage}.settings.{key}", "push_failed") for key in valid)
            continue
        finally:
            connection.close()
        for item in results:
            for key in item.get("applied") or []:
                applied.append(f"blocks.{stage}.settings.{key}")
            for key in item.get("failed") or []:
                rejected.append((f"blocks.{stage}.settings.{key}", "handler_rejected"))
    return applied, rejected


def push_live_params(settings: AgentSettings, params: dict[str, Any]) -> dict:
    """console 参数级热更（catalog 键 → 值）：分两通道下发并返回回执。

    - blocks.{stage}.settings.{field} → /internal/config/patch（P0 handler 热更）
    - 会话协议字段 → /internal/sessions/update
    部分失败正常：updated/failed 分列回报，不抛异常。
    """
    session_fields, stage_patches, unmapped = split_hot_values(params)
    applied: list[str] = []
    failed: list[dict[str, str]] = []
    if session_fields:
        hot_update(settings, session_fields)
        applied.extend(session_fields)
    if stage_patches:
        patch_applied, patch_rejected = push_handler_patches(settings, stage_patches)
        applied.extend(patch_applied)
        failed.extend({"key": key, "reason": reason} for key, reason in patch_rejected)
    failed.extend({"key": key, "reason": "unrouted"} for key in unmapped)
    return {"updated": applied, "failed": failed}


def apply_env_text(settings: AgentSettings, env_text: str | None) -> bool:
    """原子写目标 `.env`；内容没变不落盘。返回是否真的改了文件。

    console 每次下发的是**完整** `.env` 全文（基底来自 console DB），所以这里
    整体替换即可，不需要逐键合并——半写文件永远不会成为启动配置。

    `.env` 变更不会自动生效：compose `env_file` 只在容器启动时读，supervisor 重启
    pipeline 进程也拿不到新环境变量。调用方据此如实告警，不假装已经生效。
    """
    if env_text is None or not settings.target_env:
        return False
    destination = Path(settings.target_env)
    if destination.is_file():
        try:
            if destination.read_text(encoding="utf-8") == env_text:
                return False
        except OSError:
            pass  # 读不到就按「可能变了」处理，交给原子写覆盖
    apply_text_atomically(settings.target_env, env_text)
    return True


def sync_config(
    client: AgentClient,
    token: str,
    settings: AgentSettings,
    *,
    allow_restart: bool = True,
) -> dict | None:
    """一轮配置同步。返回 ack 结果；任何失败由调用方（主循环）吞掉并退避。

    ``allow_restart=False`` 用于内嵌形态：此时 pipeline 就是当前进程，
    从进程内部重启自己不可行，``start`` 类参数只登记不生效（并如实回报）。
    """
    machine_id = settings.machine_id
    if not settings.target_yaml or not machine_id:
        return None

    if_none_match = ""
    marker = Path(settings.target_yaml + ".etag")
    if marker.is_file():
        if_none_match = marker.read_text(encoding="utf-8").strip()
    status, data = client.pull_config(token, machine_id, if_none_match, partial=True)
    if status == 304:
        return None

    # P0-b：partial 拉取下，控制台把当前 profile 无落点的草稿键放在 refused 里
    # （这些键没有写进下发的 YAML/env）。如实告警，避免「保存了但机器没生效」
    # 被静默吞掉；其余键的渲染、写文件、ack 流程照常。
    refused = (data or {}).get("refused") or []
    if refused:
        preview = refused[:30]
        details = "; ".join(
            f"{item.get('key', '?')} ({item.get('reason', 'refused')})" for item in preview
        )
        extra = f"; …and {len(refused) - len(preview)} more" if len(refused) > len(preview) else ""
        logger.warning(
            "console refused {} draft key(s) for profile render; they were skipped: {}{}",
            len(refused),
            details,
            extra,
        )

    apply_text_atomically(settings.target_yaml, data["yaml_text"])
    env_changed = apply_env_text(settings, data.get("env_text"))
    marker.write_text(data["etag"], encoding="utf-8")

    # effect 真源：param_effects（catalog v3 全量 149 键）。agent.yaml 的可选
    # `effects:` 映射仍可覆盖个别键；旧值 `start` 等价 `restart`。
    effects: dict[str, str] = {key: effect for key, effect in PARAM_EFFECTS.items()}
    for key, effect in declared_effects(settings).items():
        effects[str(key)] = "restart" if effect == "start" else effect

    hot_keys = [key for key, effect in effects.items() if effect == "hot"]
    restart_keys = [key for key, effect in effects.items() if effect == "restart"]
    hot_values = values_for_keys(data["yaml_text"], hot_keys)
    restart_values = values_for_keys(data["yaml_text"], restart_keys)

    applied: dict[str, str] = {}
    rejected: list[tuple[str, str]] = []

    # ── 分段并行：hot 桶立即下发，restart 桶随后重启，互不跳过 ──────────
    # 1) hot：会话字段 → sessions/update；blocks 段 → /internal/config/patch。
    session_fields, stage_patches, unmapped = split_hot_values(hot_values)
    if session_fields:
        hot_update(settings, session_fields)
        applied.update(session_fields)
    if stage_patches:
        patch_applied, patch_rejected = push_handler_patches(settings, stage_patches)
        for dotted in patch_applied:
            stage, field = split_catalog_key(dotted)
            value = stage_patches.get(stage, {}).get(field)
            applied[dotted] = "" if value is None else str(value)
        rejected.extend(patch_rejected)
    if unmapped:
        logger.warning(
            "hot params could not be routed to any live channel (check effects mapping): {}",
            ", ".join(sorted(unmapped)),
        )

    # 2) restart：supervisor 重启重读落盘后的新 YAML（含 hot 键新值，语义一致）。
    if restart_keys:
        if allow_restart:
            restart_pipeline(settings)
            applied.update(restart_values)
        else:
            logger.warning(
                "config has restart-effect params but the agent runs inside the pipeline "
                "process; they were not applied: {}",
                ", ".join(sorted(restart_keys)),
            )

    if rejected:
        preview = rejected[:20]
        details = "; ".join(f"{key} ({reason})" for key, reason in preview)
        extra = f"; …and {len(rejected) - len(preview)} more" if len(rejected) > len(preview) else ""
        logger.warning("{} hot value(s) rejected or failed: {}{}", len(rejected), details, extra)

    if env_changed:
        # env_file 只在容器启动时读：supervisor 重启 pipeline 进程不会带上新环境
        # 变量，必须重建容器才生效。这里如实告警，不把它算进 applied。
        logger.warning(
            "target env file {} was updated; container recreate is required for the new "
            "values to take effect",
            settings.target_env,
        )

    client.report(
        token,
        {
            "config_version": data["config_version"],
            "applied_at": data.get("rendered_at", ""),
            "values": applied,
        },
    )
    return client.ack(
        token, {"config_version": data["config_version"], "ok": True, "error": None}
    )
