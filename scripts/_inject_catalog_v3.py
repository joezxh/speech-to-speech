"""一次性：parameter-catalog.yaml v2 → v3，注入 effect 分级字段。

effect 枚举：hot（进程内热更）/ restart（supervisor 重启生效）/ container（容器重建）。
effect_note：短备注（条件 hot、派生重算等）。来源：2026-12-23 三方盘点
（catalog v2 × arguments_classes metadata × param_schema.json）。
"""
from __future__ import annotations

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YAML_PATH = ROOT / "docs" / "scene" / "parameter-catalog.yaml"

# yaml_path → (effect, effect_note)
EFFECT: dict[str, tuple[str, str]] = {
    # ── blocks.llm ────────────────────────────────────────────────
    "blocks.llm.backend": ("restart", "切后端需重启"),
    "blocks.llm.kind": ("restart", "结构键"),
    "blocks.llm.settings.enable_lang_prompt": ("hot", ""),
    "blocks.llm.settings.init_chat_prompt": ("hot", "构造期快照，影响新会话"),
    "blocks.llm.settings.init_chat_role": ("hot", ""),
    "blocks.llm.settings.model_name": ("hot", "仅远程后端；本地后端 restart"),
    "blocks.llm.settings.api_key": ("hot", "仅远程后端，重建 client"),
    "blocks.llm.settings.base_url": ("hot", "仅远程后端，重建 client"),
    "blocks.llm.settings.reasoning_effort": ("hot", "chat-completions"),
    "blocks.llm.settings.stream": ("hot", "responses-api"),
    "blocks.llm.settings.stream_batch_sentences": ("hot", ""),
    # ── blocks.stt ────────────────────────────────────────────────
    "blocks.stt.backend": ("restart", "切后端需重启"),
    "blocks.stt.kind": ("restart", "结构键"),
    "blocks.stt.settings.stt_device": ("restart", ""),
    "blocks.stt.settings.stt_language": ("hot", ""),
    "blocks.stt.settings.stt_model_name": ("hot", "仅 openai 系远程；本地 restart"),
    # ── blocks.tts ────────────────────────────────────────────────
    "blocks.tts.backend": ("restart", "切后端需重启"),
    "blocks.tts.kind": ("restart", "结构键"),
    "blocks.tts.settings.qwen3_tts_backend": ("restart", "ggml/torch"),
    "blocks.tts.settings.tts_device": ("restart", ""),
    "blocks.tts.settings.tts_language": ("hot", ""),
    "blocks.tts.settings.tts_model_name": ("restart", ""),
    "blocks.tts.settings.qwen3_tts_non_streaming_mode": ("hot", "推理期读取"),
    "blocks.tts.settings.qwen3_tts_streaming_chunk_size": ("hot", "推理期读取"),
    # ── blocks.vad（钩子随本次修复补齐）──────────────────────────
    "blocks.vad.backend": ("restart", "silero/firered"),
    "blocks.vad.kind": ("restart", "结构键"),
    "blocks.vad.settings.min_silence_ms": ("hot", ""),
    "blocks.vad.settings.min_speech_ms": ("hot", "含派生字段重算"),
    "blocks.vad.settings.short_segment_merge_ms": ("hot", ""),
    "blocks.vad.settings.smart_turn": ("restart", "analyzer 构造期创建"),
    "blocks.vad.settings.smart_turn_model_path": ("restart", ""),
    "blocks.vad.settings.speculative_reopen_ms": ("hot", "含派生字段重算"),
    "blocks.vad.settings.thresh": ("hot", ""),
    "blocks.vad.settings.unanswered_reopen_ms": ("hot", "含派生字段重算"),
    "blocks.vad.settings.vad_firered_model_dir": ("restart", ""),
    # ── deployment / evals / integrations / pipelines ─────────────
    "deployment.external_console.allocator_mode": ("restart", ""),
    "deployment.external_console.console_lb_mode": ("restart", ""),
    "deployment.external_console.instances_seed_path": ("restart", ""),
    "deployment.external_console.speech_to_speech_url": ("restart", ""),
    "evals.big_bench_audio.api_key": ("restart", ""),
    "evals.big_bench_audio.eval_args": ("restart", ""),
    "evals.big_bench_audio.job_id": ("restart", ""),
    "evals.big_bench_audio.label": ("restart", ""),
    "evals.big_bench_audio.llm_base_url": ("restart", ""),
    "evals.big_bench_audio.llm_model": ("restart", ""),
    "evals.big_bench_audio.push_to_hub": ("restart", ""),
    "evals.big_bench_audio.report_dir": ("restart", ""),
    "evals.big_bench_audio.serve_args": ("restart", ""),
    "evals.big_bench_audio.source_revision": ("restart", ""),
    "evals.big_bench_audio.subset": ("restart", ""),
    "integrations.callback.console_config_url": ("restart", ""),
    "integrations.callback.java_base": ("restart", ""),
    "integrations.callback.meeting_internal_token": ("restart", ""),
    "integrations.callback.meeting_tenant_id": ("restart", ""),
    "integrations.internal.admin_token": ("restart", ""),
    "integrations.internal.token": ("restart", ""),
    "integrations.observability.duplex_kv_bridge_url": ("restart", ""),
    "integrations.observability.metrics_log": ("restart", ""),
    "integrations.observability.metrics_log_backups": ("restart", ""),
    "integrations.observability.metrics_log_max_bytes": ("restart", ""),
    "integrations.paths.qwen3_tts_model_path": ("restart", ""),
    "integrations.paths.qwen3_tts_repo": ("restart", ""),
    "integrations.paths.silero_vad_repo_path": ("restart", ""),
    "integrations.providers.anthropic_api_key": ("restart", ""),
    "integrations.providers.audio_llm_api_key": ("restart", ""),
    "integrations.providers.dashscope_api_key": ("restart", ""),
    "integrations.providers.drama3_api_key": ("restart", ""),
    "integrations.providers.hf_token": ("restart", ""),
    "integrations.providers.minimax_api_key": ("restart", ""),
    "integrations.providers.openai_api_key": ("restart", ""),
    "integrations.ser.api_key": ("restart", ""),
    "integrations.ser.base_url": ("restart", ""),
    "integrations.ser.max_inflight": ("restart", ""),
    "integrations.ser.min_confidence": ("restart", ""),
    "integrations.ser.min_margin": ("restart", ""),
    "integrations.ser.provider": ("restart", ""),
    "integrations.ser.silence_rms_floor": ("restart", ""),
    "integrations.ser.timeout_ms": ("restart", ""),
    "integrations.ser.wait_timeout_s": ("restart", ""),
    "integrations.voiceprint.api_key": ("restart", ""),
    "integrations.voiceprint.device": ("restart", ""),
    "integrations.voiceprint.encoder_dir": ("restart", ""),
    "integrations.voiceprint.infer_timeout_ms": ("restart", ""),
    "integrations.voiceprint.max_audio_ms": ("restart", ""),
    "integrations.voiceprint.max_bytes": ("restart", ""),
    "integrations.voiceprint.max_concurrency": ("restart", ""),
    "integrations.voiceprint.min_speech_ms": ("restart", ""),
    "integrations.voiceprint.model": ("restart", ""),
    "integrations.voiceprint.queue_capacity": ("restart", ""),
    "pipelines.prod.num_pipelines": ("restart", ""),
    "pipelines.prod.options.diarization": ("restart", ""),
    "pipelines.prod.options.diarization_dtype": ("restart", ""),
    "pipelines.prod.options.diarization_model_name": ("restart", ""),
    "pipelines.prod.options.enable_live_transcription": ("restart", ""),
    "pipelines.prod.options.enable_visemes": ("restart", ""),
    "pipelines.prod.options.stv_device": ("restart", ""),
    "pipelines.prod.options.stv_model_name": ("restart", ""),
    "pipelines.prod.stages.llm": ("restart", ""),
    "pipelines.prod.stages.stt": ("restart", ""),
    "pipelines.prod.stages.tts": ("restart", ""),
    "pipelines.prod.stages.vad": ("restart", ""),
    # ── runtime ───────────────────────────────────────────────────
    "runtime.agent.console_url": ("restart", ""),
    "runtime.agent.declaration_file": ("restart", ""),
    "runtime.agent.deployment_manifest": ("restart", ""),
    "runtime.agent.enabled": ("restart", ""),
    "runtime.agent.heartbeat_s": ("restart", ""),
    "runtime.agent.log_max_lines": ("restart", ""),
    "runtime.agent.machine_id": ("restart", ""),
    "runtime.agent.pipeline_host": ("restart", ""),
    "runtime.agent.pipeline_log": ("restart", ""),
    "runtime.agent.pipeline_port": ("restart", ""),
    "runtime.agent.register_code": ("restart", ""),
    "runtime.agent.supervisor_program": ("restart", ""),
    "runtime.agent.supervisor_socket": ("restart", ""),
    "runtime.agent.target_env": ("restart", ""),
    "runtime.agent.target_yaml": ("restart", ""),
    "runtime.agent.token_file": ("restart", ""),
    "runtime.instance.id": ("restart", ""),
    "runtime.livekit_worker.agent_name": ("restart", ""),
    "runtime.livekit_worker.api_key": ("restart", ""),
    "runtime.livekit_worker.api_secret": ("restart", ""),
    "runtime.livekit_worker.asr_base_url": ("restart", ""),
    "runtime.livekit_worker.asr_max_attempts": ("restart", ""),
    "runtime.livekit_worker.asr_max_segment_sec": ("restart", ""),
    "runtime.livekit_worker.asr_mode": ("restart", ""),
    "runtime.livekit_worker.diarization_base_url": ("restart", ""),
    "runtime.livekit_worker.diarization_max_subsegments": ("restart", ""),
    "runtime.livekit_worker.diarization_min_sub_sec": ("restart", ""),
    "runtime.livekit_worker.diarization_timeout_sec": ("restart", ""),
    "runtime.livekit_worker.health_port": ("restart", ""),
    "runtime.livekit_worker.load_threshold": ("restart", ""),
    "runtime.livekit_worker.max_speech_sec": ("restart", ""),
    "runtime.livekit_worker.ser_gateway_base_url": ("restart", ""),
    "runtime.livekit_worker.ser_health_path": ("restart", ""),
    "runtime.livekit_worker.url": ("restart", ""),
    "runtime.livekit_worker.vad_min_silence_sec": ("restart", ""),
    "runtime.livekit_worker.vad_min_speech_sec": ("restart", ""),
    "runtime.livekit_worker.vad_prefix_padding_sec": ("restart", ""),
    "runtime.livekit_worker.voice_asr_model": ("restart", ""),
    "runtime.livekit_worker.voice_gateway_base_url": ("restart", ""),
    "runtime.process_env.hf_hub_offline": ("container", "import 期投影 env"),
    "runtime.process_env.nltk_data": ("container", "import 期路径投影"),
    "runtime.process_env.parakeet_cuda_graphs": ("container", "import 期投影 env"),
    "runtime.process_env.pytorch_cuda_alloc_conf": ("container", "import 期投影 env"),
    "runtime.process_env.tokenizers_parallelism": ("container", "import 期投影 env"),
    "runtime.process_env.transformers_offline": ("container", "import 期投影 env"),
    "runtime.server.host": ("restart", "重启窗口期连接可自愈"),
    "runtime.server.ice_servers": ("restart", ""),
    "runtime.server.port": ("restart", "重启窗口期连接可自愈"),
}


def main() -> int:
    doc = yaml.safe_load(YAML_PATH.read_text(encoding="utf-8"))
    params = doc["parameters"]
    assert len(params) == 149, f"expect 149 params, got {len(params)}"
    missing = []
    for p in params:
        key = p["yaml_path"]
        if key not in EFFECT:
            missing.append(key)
            continue
        effect, note = EFFECT[key]
        p["effect"] = effect
        if note:
            p["effect_note"] = note
    if missing:
        print("MISSING effect for:", *missing, sep="\n  ")
        return 1
    doc["schema"] = "s2s-parameter-catalog-v3"
    doc["generated_at"] = "2026-12-23"
    doc["effect_stats"] = {
        level: sum(1 for p in params if p["effect"] == level)
        for level in ("hot", "restart", "container")
    }
    # 覆盖率口径：hot + restart（container 未覆盖）
    covered = doc["effect_stats"]["hot"] + doc["effect_stats"]["restart"]
    doc["coverage"] = f"{covered}/{len(params)}"
    yaml_text = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120)
    YAML_PATH.write_text(yaml_text, encoding="utf-8", newline="\n")
    print(f"v3 written: {doc['effect_stats']} coverage={doc['coverage']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
