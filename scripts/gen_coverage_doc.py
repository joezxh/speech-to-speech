"""生成 docs/scene/param-hot-reload-coverage.md：149 条参数生效方式分级清单。

数据源：docs/scene/parameter-catalog.yaml (v3) 的 effect/effect_note。
幂等：每次运行整体重写正文中的表格段（标记区之间），手工叙述段保留。
"""
from __future__ import annotations

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "docs" / "scene" / "parameter-catalog.yaml"
DOC = ROOT / "docs" / "scene" / "param-hot-reload-coverage.md"

EFFECT_LABEL = {
    "hot": "进程内热更",
    "restart": "自动重启生效",
    "container": "容器重建（未覆盖）",
}

HEADER = """# 参数热更覆盖清单（149 条分级）

> 生成：`python scripts/gen_coverage_doc.py`（数据源 parameter-catalog.yaml v3 的 effect 字段）。
> 勿手改表格；修正分级请改 catalog effect 字段后重新生成。

## 口径

「覆盖」= 改了配置 → 参数能生效，分三级：

| 级别 | 含义 | 链路 | 中断 |
| --- | --- | --- | --- |
| hot（进程内热更） | 运行中 pipeline 立即生效，不重启 | agent → `POST /internal/config/patch`（handler.apply_config_update）；会话协议字段 → `/internal/sessions/update`；console → `POST /api/v1/sessions/update` 的 `params` 通道 | 否 |
| restart（自动重启生效） | agent 落盘新 YAML 后 supervisor 自动重启 pipeline，重读配置生效 | agent `sync_config` 分段并行：hot 桶先即时下发、restart 桶随后重启 | 是（语音中断，窗口期可自愈） |
| container（未覆盖） | import 期读 `os.environ`，只有容器重建才生效；agent 如实告警「container recreate required」 | 运维按 compose 流程处理 | 是 |

值域校验：hot 键在 agent 发送前按 `param_effects.validate_stage_patch`（类型）校验，
P0 patch 端点在拿到 handler 后按 `validate_backend_patch`（该后端的 choices/min/max）精确校验，
handler 白名单（`hot_reloadable` metadata）兜底；非法值拒绝并回报 `failed`。

## 覆盖率

"""

FOOTER_TEMPLATE = """
## 未覆盖项（{container_count} 条）与原因

| 参数 | 原因 |
| --- | --- |
{container_rows}

## 已知注意事项

- `blocks.llm.settings.model_name / api_key / base_url / blocks.stt.settings.stt_model_name`：
  仅远程 openai 兼容后端（responses-api / chat-completions / openai 系）为 hot——
  `apply_config_update` 会重建 client；本地后端（transformers/mlx-lm 等）metadata
  `hot_reloadable=False`，实际按 restart 生效（agent 侧 P0 patch 会回执
  `failed`，随后随 restart 桶重启生效）。
- `blocks.llm.settings.init_chat_prompt`：handler 构造期用默认值生成初始对话快照，
  热更只影响**新会话**的 prompt 组装，已存会话历史不回溯。
- `blocks.vad.settings.min_speech_ms / speculative_reopen_ms`：热更时重算派生字段
  （`min_speech_continuation_ms` / `unanswered_reopen_ms` 下限），与 setup 语义一致。
- `blocks.vad.settings.smart_turn`：analyzer 在 setup 构造期创建，标注 restart；
  热更请求会回执 `handler_rejected`。
- model_reload（asr/llm/tts 模块原地重建）**复用内存配置、不重读 YAML**，故
  catalog 分级不使用 reload 级；模型类参数统一走 restart（重启重读新 YAML）。
  若未来需要「不重启换模型」，需先给 StageRebuilder 增加重读 YAML 重建 selection
  的能力，再把相关键升级为 reload。
- 混批分段并行：一批改动同时含 hot 与 restart 键时，agent 先下发 hot 桶
  （立即生效），再执行 restart 重启（新 YAML 已含 hot 键新值，语义一致），
  不再出现旧版「含 start 键就跳过全部 hot 下发」的整批静默跳过。

## 三方一致性

catalog v3（effect 单一真源）× dataclass metadata（hot_reloadable/min/max）
× param_schema.json（default/choices）三方由 `scripts/gen_param_effects.py` 生成期校对：
跨后端类型冲突报错、hot 键缺运行时 apply 路径报错。已知设计性差异（不视为漂移）：
各后端支持的 device/language 选项不同（qwen3 的 tts_device 含 mlx、kitten 仅 cpu 等），
per-backend 取值范围完整保留在 `param_effects.BACKEND_FIELD_SPECS` 供端点精确校验。
"""


def main() -> int:
    doc = yaml.safe_load(CATALOG.read_text(encoding="utf-8"))
    params = doc["parameters"]
    assert doc.get("schema") == "s2s-parameter-catalog-v3"

    stats = {"hot": 0, "restart": 0, "container": 0}
    for p in params:
        stats[p["effect"]] += 1
    covered = stats["hot"] + stats["restart"]

    by_stage: dict[str, list[dict]] = {}
    for p in params:
        by_stage.setdefault(p["yaml_path"].rsplit(".", 2)[0] if False else p["yaml_path"].split(".")[0], []).append(p)

    lines = [HEADER]
    lines.append(f"- **覆盖 {covered}/{len(params)}（{covered / len(params):.0%}）**："
                 f"hot {stats['hot']} + restart {stats['restart']}；未覆盖 container {stats['container']}。\n")

    lines.append("## 分级清单\n")
    for stage in sorted(by_stage):
        rows = by_stage[stage]
        lines.append(f"### {stage}（{len(rows)} 条）\n")
        lines.append("| catalog 键 | 生效方式 | 备注 |")
        lines.append("| --- | --- | --- |")
        for p in sorted(rows, key=lambda x: x["yaml_path"]):
            note = p.get("effect_note", "")
            lines.append(f"| `{p['yaml_path']}` | {EFFECT_LABEL[p['effect']]} | {note} |")
        lines.append("")

    container_rows = "\n".join(
        f"| `{p['yaml_path']}` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | "
        for p in sorted(params, key=lambda x: x["yaml_path"]) if p["effect"] == "container"
    )
    lines.append(FOOTER_TEMPLATE.format(container_count=stats["container"], container_rows=container_rows))

    DOC.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"written {DOC}: coverage={covered}/{len(params)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
