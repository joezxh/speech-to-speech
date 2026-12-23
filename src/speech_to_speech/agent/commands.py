"""机器命令执行器：console 下达 → 本机真动作 → 回执（不阻塞语音链路）。

重启走 supervisor XML-RPC，健康检查读 agent.yaml 声明的 health_path 真探测。
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from loguru import logger

from speech_to_speech.agent import config_sync, engine_client, pipeline_inspect
from speech_to_speech.agent.collectors import collect_workloads

PROBE_TIMEOUT_S = 2.0
PIPELINE_REPORT_KINDS = ("catalog", "graph", "engine_info")

# model_reload 契约：模块白名单与规范顺序（asr → llm → tts）。
RELOAD_MODULES = ("asr", "llm", "tts")
DEFAULT_DRAIN_TIMEOUT_MS = 5000


def normalize_reload_request(payload: dict) -> dict:
    """校验并规范化 model_reload payload；非法参数抛 ValueError。

    console API 用 camelCase，agent 内部统一 snake_case（与 serviceId 一致）。
    """
    if not isinstance(payload, dict):
        raise ValueError("payload must be a dict")
    raw_modules = payload.get("modules")
    if not isinstance(raw_modules, (list, tuple)) or not raw_modules:
        raise ValueError("modules must be a non-empty list")
    selected = set()
    for module in raw_modules:
        if not isinstance(module, str) or module not in RELOAD_MODULES:
            raise ValueError(f"modules contains unsupported value: {module!r}")
        selected.add(module)
    modules = [module for module in RELOAD_MODULES if module in selected]

    scope = str(payload.get("scope", "all") or "all")
    if scope not in ("all", "unit"):
        raise ValueError(f"scope must be all or unit, got {scope!r}")
    unit_index = payload.get("unit_index", payload.get("unitIndex"))
    if scope == "unit" and unit_index is None:
        raise ValueError("unitIndex is required when scope=unit")
    if unit_index is not None:
        try:
            unit_index = int(unit_index)
        except (TypeError, ValueError):
            raise ValueError(f"unitIndex must be an integer, got {unit_index!r}") from None

    timeout = payload.get("drain_timeout_ms", payload.get("drainTimeoutMs", DEFAULT_DRAIN_TIMEOUT_MS))
    try:
        drain_timeout_ms = int(timeout)
    except (TypeError, ValueError):
        raise ValueError(f"drainTimeoutMs must be an integer, got {timeout!r}") from None
    if drain_timeout_ms < 0:
        raise ValueError("drainTimeoutMs must not be negative")

    config_version = payload.get("config_version", payload.get("configVersion", ""))
    return {
        "modules": modules,
        "scope": scope,
        "unit_index": unit_index,
        "drain": bool(payload.get("drain", True)),
        "drain_timeout_ms": drain_timeout_ms,
        "config_version": str(config_version or ""),
        "reason": str(payload.get("reason", "") or ""),
    }


def _model_reload(
    command: dict,
    client,
    token: str,
    reload_provider,
) -> tuple[bool, dict, str]:
    """校验参数后投递重载工作线程，同步回执 accepted。"""
    try:
        request = normalize_reload_request(command.get("payload") or {})
    except ValueError as exc:
        return False, {"stage": "validation"}, str(exc)

    command_id = str(command.get("command_id") or "")

    def on_progress(progress: dict) -> None:
        """阶段进度与终态都经 report_command 回执 console；失败只记日志。"""
        if not command_id:
            return
        status = str(progress.get("status") or "")
        terminal = status in {"succeeded", "failed"}
        result = dict(progress)
        if not terminal:
            result = {"status": "progress", "progress": progress}
        try:
            client.report_command(
                token, command_id, ok=status != "failed", result=result,
                error=str(progress.get("error", ""))[:512],
            )
        except Exception as exc:  # noqa: BLE001 - 回执失败不影响重载线程
            logger.warning("model reload progress receipt failed: {}", exc)

    task_id = reload_provider(request, on_progress)
    return (
        True,
        {
            "status": "accepted",
            "stage": "queued",
            "taskId": str(task_id),
            "modules": request["modules"],
        },
        "",
    )


def _reboot(settings) -> tuple[bool, dict, str]:
    config_sync.restart_pipeline(settings)
    return True, {"restarted": True}, ""


def _service_matches(workload: dict, service_id: str) -> bool:
    kind = str(workload.get("kind") or "")
    port = workload.get("port")
    keys = {kind, f"{kind}:{port}"} if port is not None else {kind}
    return service_id in keys


def _payload_probe_url(payload: Any) -> tuple[str | None, str | None]:
    """从命令 payload 提取合法的 http(s) 探测地址。

    返回 ``(url, error)``：两者皆空表示未提供 endpoint/url；url 为空且
    error 非空表示提供了但不合法。
    """

    if not isinstance(payload, dict):
        return None, None
    raw = str(payload.get("endpoint") or payload.get("url") or "").strip()
    if not raw:
        return None, None
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None, f"invalid endpoint url: {raw}"
    return raw, None


def _http_endpoint_check(url: str) -> tuple[bool, dict, str]:
    """对 console 下发的 endpoint 做有界 HTTP 探测（不引入新依赖）。"""

    try:
        response = httpx.get(url, timeout=PROBE_TIMEOUT_S)
    except httpx.HTTPError as exc:
        return (
            False,
            {
                "reachable": False,
                "ok": False,
                "status": "unreachable",
                "reason": "endpoint_unreachable",
                "url": url,
                "error": str(exc)[:300],
            },
            f"endpoint unreachable: {exc}"[:300],
        )
    reachable = response.status_code < 400
    return (
        reachable,
        {
            "reachable": reachable,
            "ok": reachable,
            "status": "ok" if reachable else "http_error",
            "status_code": response.status_code,
            "url": url,
            "source": "endpoint",
        },
        "" if reachable else f"http {response.status_code}",
    )


def _health_check(
    settings, service_id: str, payload: dict | None = None
) -> tuple[bool, dict, str]:
    if not service_id:
        return False, {"reachable": None, "reason": "service_id_missing"}, "service id missing"
    workload = next(
        (w for w in collect_workloads(settings) if _service_matches(w, service_id)), None
    )
    if workload is None:
        # workload 未匹配时，若 console 下发了合法 endpoint/url，做一次有界
        # HTTP 探测（服务注册表里的外部地址可能不在本机 workload 快照中）。
        probe_url, url_error = _payload_probe_url(payload)
        if url_error:
            return (
                False,
                {"reachable": None, "ok": False, "reason": "invalid_endpoint"},
                url_error,
            )
        if probe_url:
            return _http_endpoint_check(probe_url)
        return False, {"reachable": None, "reason": "service_not_found"}, "service not found"
    path = str(workload.get("health_path") or "")
    address = str(workload.get("listen") or workload.get("public_addr") or "")
    if not path or not address:
        return False, {"reachable": None, "reason": "no_probe_target"}, "no health path or address"
    response = httpx.get(f"http://{address.rstrip('/')}{path}", timeout=PROBE_TIMEOUT_S)
    reachable = response.status_code < 400
    return (
        reachable,
        {
            "reachable": reachable,
            "ok": reachable,
            "status": "ok" if reachable else "http_error",
            "status_code": response.status_code,
            "url": f"http://{address.rstrip('/')}{path}",
        },
        "" if reachable else f"http {response.status_code}",
    )


def _pipeline_inspect(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    """采集本机引擎目录/运行图/运行信息，逐项上报 console。"""
    kinds = [
        str(kind)
        for kind in (command.get("payload") or {}).get("kinds", list(PIPELINE_REPORT_KINDS))
        if str(kind) in PIPELINE_REPORT_KINDS
    ] or list(PIPELINE_REPORT_KINDS)
    engine = engine_client.EngineClient.from_settings(settings)
    collectors = {
        "catalog": pipeline_inspect.collect_catalog,
        "graph": pipeline_inspect.collect_graph,
        "engine_info": pipeline_inspect.collect_engine_info,
    }
    payloads = {kind: collectors[kind](engine) for kind in kinds}
    # 引擎版本真源：catalog.engine_version（pipeline 内置版本），兜底本机包版本。
    # 三个 kind 各自独立 report_pipeline → 每个 payload 顶层都要补这俩元信息，
    # 后端 pipe_agent_sync_service.handle_report 从 engine_info payload 读 pipelineVersion。
    _catalog = payloads.get("catalog") or {}
    pipeline_version = str(
        _catalog.get("engine_version") or pipeline_inspect.package_version() or ""
    ).strip()
    generated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    for payload in payloads.values():
        if isinstance(payload, dict):
            payload.setdefault("pipelineVersion", pipeline_version)
            payload.setdefault("generatedAt", generated_at)
    digest = pipeline_inspect.pipeline_digest(
        payloads.get("catalog", {}), payloads.get("graph", {})
    )
    for kind, payload in payloads.items():
        client.report_pipeline(
            token,
            {"kind": kind, "pipeline_digest": digest, "payload": payload},
        )
    return True, {"kinds": kinds, "pipeline_digest": digest}, ""


def _pipeline_validate(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    payload = command.get("payload") or {}
    yaml_text = payload.get("yaml_text", payload.get("yamlText", ""))
    if not isinstance(yaml_text, str) or not yaml_text.strip():
        return False, {"stage": "validation"}, "yaml_text is required"
    engine = engine_client.EngineClient.from_settings(settings)
    result = engine.validate(yaml_text, payload.get("environ"))
    ok = bool(result.get("ok"))
    return ok, result, "" if ok else "engine validation failed"


def _refresh_model_cards(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    engine = engine_client.EngineClient.from_settings(settings)
    snapshot = pipeline_inspect.collect_model_cards(engine)
    client.report_model_cards(token, snapshot)
    return True, {"cards": len(snapshot.get("cards") or []), "backends": len(snapshot.get("backends") or [])}, ""


def _refresh_model_deployments(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    snapshot = pipeline_inspect.collect_model_deployments(settings)
    client.report_model_deployments(token, snapshot)
    return True, {"deployments": len(snapshot.get("deployments") or [])}, ""


def _sessions_update(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    payload = command.get("payload") or {}
    session = payload.get("session")
    params = payload.get("params")
    if not isinstance(session, dict) and not isinstance(params, dict):
        return False, {"reason": "invalid_payload"}, "session or params payload is required"
    result: dict = {}
    if isinstance(params, dict) and params:
        # 参数级热更（catalog 键 → 值）：blocks 段走 config/patch，会话字段走
        # sessions/update；部分失败在 updated/failed 里分列，不阻塞另一通道。
        result.update(config_sync.push_live_params(settings, params))
    if isinstance(session, dict) and session:
        session_result = config_sync.apply_session_patch(
            settings, session, scope=str(payload.get("scope") or "all"), target=payload.get("target")
        )
        result["updated"] = sorted(
            {*(result.get("updated") or []), *(session_result.get("updated") or [])}
        )
        result["failed"] = [*(result.get("failed") or []), *(session_result.get("failed") or [])]
        result["perPipeline"] = session_result.get("perPipeline") or session_result
    return True, result, ""


def _verify_service(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    payload = command.get("payload") or {}
    service_id = str(payload.get("service_id") or "")
    if not service_id:
        return False, {"stage": "verification"}, "service_id is required"
    ok, result, error = _health_check(settings, service_id, payload)
    return ok, {**result, "service_id": service_id}, error


def _verify_model(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    model_id = str((command.get("payload") or {}).get("model_id") or "")
    if not model_id:
        return False, {"stage": "verification"}, "model_id is required"
    engine = engine_client.EngineClient.from_settings(settings)
    cards = pipeline_inspect.collect_model_cards(engine).get("cards") or []
    found = next((card for card in cards if str(card.get("id")) == model_id), None)
    return found is not None, {"model": found}, "" if found else "model not found"


def _machine_diagnose(command: dict, settings, client, token: str) -> tuple[bool, dict, str]:
    """一次机器测试：聚合采集、快照与日志上报，命令回执只保留摘要。

    各采集段独立降级：连通性失败也照常回执其余段落，由 console 决定
    面板展示为"部分可用"还是"不可达"。完整日志/目录/运行图不入回执。
    """
    try:
        engine = engine_client.EngineClient.from_settings(settings)
    except Exception as exc:  # noqa: BLE001 - 令牌缺失也给出结构化回执
        return (
            False,
            {
                "connectivity": {"ok": False, "reachable": False, "error": str(exc)},
                "pipeline": {"models": {}, "params": {}, "vram_gb": None, "ok": False},
                "resources": {},
                "deployment": {"runtime": {}, "declared": {}, "ok": False},
                "logs": {"sources": [], "lines": 0, "bytes": 0, "ok": False, "uploaded": 0},
                "digest": "", "reported_kinds": [], "errors": {"engine": str(exc)},
            },
            str(exc)[:512],
        )

    data = pipeline_inspect.collect_machine_diagnosis(settings, engine=engine)
    errors: dict[str, str] = data["errors"]

    reported: list[str] = []
    for kind in PIPELINE_REPORT_KINDS:
        body = data.get(kind)
        if not body:
            continue
        try:
            client.report_pipeline(
                token,
                {"kind": kind, "pipeline_digest": data["digest"], "payload": body},
            )
            reported.append(kind)
        except Exception as exc:  # noqa: BLE001 - 快照上报失败不影响其余回执
            errors[f"report_{kind}"] = f"{type(exc).__name__}: {exc}"

    log_rows = data.pop("log_rows", [])
    uploaded = 0
    if log_rows:
        try:
            response = client.upload_logs(token, log_rows) or {}
            written = response.get("written") if isinstance(response, dict) else None
            uploaded = (
                sum(int(value) for value in written.values())
                if isinstance(written, dict) else len(log_rows)
            )
        except Exception as exc:  # noqa: BLE001
            errors["logs_upload"] = f"{type(exc).__name__}: {exc}"

    for kind in PIPELINE_REPORT_KINDS:
        data.pop(kind, None)
    data["reported_kinds"] = reported
    data["logs"]["uploaded"] = uploaded

    error = "; ".join(f"{key}: {value}" for key, value in errors.items())[:512]
    return bool(data["connectivity"]["ok"]), data, error


def execute(
    command: dict,
    settings,
    client,
    token: str,
    *,
    allow_restart: bool = True,
    reload_provider=None,
) -> tuple[bool, dict, str]:
    """返回 (ok, result, error)；未知类型按失败回执，绝不静默成功。

    ``allow_restart=False`` 用于内嵌形态：此时 pipeline 就是当前进程，
    从进程内部通过 supervisor 重启自己不可行，重启类命令一律明确失败。

    ``reload_provider`` 仅关键字、默认 None：存在时用于 model_reload 的
    进程内模块级重建；缺失时明确降级为 reboot（独立进程形态）。
    """
    kind = str(command.get("kind") or "")
    payload = command.get("payload") or {}
    if kind == "model_reload" and reload_provider is not None:
        return _model_reload(command, client, token, reload_provider)
    if kind == "reboot":
        if not allow_restart:
            return False, {"reason": "not_supported_in_embedded_mode"}, (
                "restarting the pipeline is not supported while the agent runs "
                "inside the pipeline process"
            )
        return _reboot(settings)
    if kind == "model_reload":
        if not allow_restart:
            return False, {"reason": "not_supported_in_embedded_mode"}, (
                "model_reload requires a live pipeline coordinator; the standalone "
                "agent cannot restart the pipeline from inside the process"
            )
        ok, result, error = _reboot(settings)
        if ok:
            result = {**result, "degraded": "reboot"}
        return ok, result, error
    if kind == "health_check":
        return _health_check(
            settings,
            str(payload.get("service_id") or ""),
            payload if isinstance(payload, dict) else None,
        )
    if kind == "pipeline_inspect":
        return _pipeline_inspect(command, settings, client, token)
    if kind == "pipeline_validate":
        return _pipeline_validate(command, settings, client, token)
    if kind == "sessions_update":
        return _sessions_update(command, settings, client, token)
    if kind == "refresh_model_cards":
        return _refresh_model_cards(command, settings, client, token)
    if kind == "refresh_model_deployments":
        return _refresh_model_deployments(command, settings, client, token)
    if kind == "verify_service":
        return _verify_service(command, settings, client, token)
    if kind == "verify_model":
        return _verify_model(command, settings, client, token)
    if kind == "machine_diagnose":
        return _machine_diagnose(command, settings, client, token)
    return False, {"reason": "unsupported_kind"}, f"unsupported command kind: {kind}"


def execute_command(
    command: dict,
    settings,
    client,
    token: str,
    allow_restart: bool = True,
    reload_provider=None,
) -> tuple[bool, dict, str]:
    """Call :func:`execute` with optional switches only when they matter.

    The default path keeps the historical four-argument call shape, so an
    existing override of ``execute`` (a stub, a wrapper) keeps working.
    """
    kwargs = {}
    if not allow_restart:
        kwargs["allow_restart"] = False
    if reload_provider is not None:
        kwargs["reload_provider"] = reload_provider
    if kwargs:
        return execute(command, settings, client, token, **kwargs)
    return execute(command, settings, client, token)


def poll_and_run_detailed(
    client,
    token: str,
    settings,
    *,
    limit: int = 10,
    allow_restart: bool = True,
    reload_provider=None,
) -> list[dict]:
    """每 tick 的独立步骤：任何单条命令失败都照常回执，绝不影响主循环。

    返回逐条回执，供控制接口展示；:func:`poll_and_run` 只关心条数。
    回执本身失败只记日志，不影响同批剩余命令的回执（D5）。
    """
    commands = client.pull_commands(token, limit=limit)
    receipts: list[dict] = []
    for command in commands:
        command_id = str(command.get("command_id") or "")
        try:
            ok, result, error = execute_command(
                command, settings, client, token, allow_restart, reload_provider
            )
        except Exception as exc:  # noqa: BLE001 - 命令失败要回执给 console，不是吞掉
            ok, result, error = False, {}, f"{type(exc).__name__}: {exc}"
            logger.warning("machine command {} failed: {}", command_id, exc)
        try:
            client.report_command(
                token, command_id, ok=ok, result=result, error=error[:512]
            )
        except Exception as exc:  # noqa: BLE001 - 单次回执失败不能丢掉同批其余回执
            logger.warning("machine command {} receipt failed: {}", command_id, exc)
        receipts.append(
            {
                "command_id": command_id,
                "kind": str(command.get("kind") or ""),
                "ok": ok,
                "result": result,
                "error": error,
            }
        )
    return receipts


def poll_and_run(
    client,
    token: str,
    settings,
    *,
    limit: int = 10,
    allow_restart: bool = True,
) -> int:
    """拉取并执行本机待办命令，返回执行条数。"""
    return len(
        poll_and_run_detailed(
            client, token, settings, limit=limit, allow_restart=allow_restart
        )
    )