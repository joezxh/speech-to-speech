from __future__ import annotations

from fastapi import FastAPI


def register_api_routers(app: FastAPI) -> None:
    """Single place where route groups are added, in prefix order.

    /api/v1 (JWT), /api (anonymous), /v1 (reverse proxy) — never reordered,
    because the SPA catch-all is registered after this call returns.
    """
    from app.routers import (  # noqa: PLC0415 - import cycle avoidance
        ops_agent,
        audio_proxy,
        ops_audit,
        auth,
        cb_callbacks,
        catalog,
        bas_clusters,
        cfg_profiles,
        health,
        bas_instances,
        ops_lb,
        live_transcripts,
        logs,
        bas_machines,
        mdl_models,
        mdl_backends,
        mdl_providers,
        pipe_pipeline,
        pipe_templates,
        cfg_profiles,
        realtime,
        runtime,
        sessions,
        sess_records,
        mdl_services,
        smart_settings,
        status,
        cfg_templates,
        meta_catalog,
        metadata_dictionary,
        ops_tokens,
        tool_definitions,
        ops_traffic,
        ops_turn_latency,
        ops_kv_probe,
        bas_voices,
    )
    from app.routers.demo import ROUTERS as DEMO_ROUTERS  # noqa: PLC0415

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    # 参数元数据 CRUD（设计 2026-12-07 §3.4）：读 operator 可看，写仅管理员。
    app.include_router(meta_catalog.router)
    # 模型能力元数据字典（只读）：复用 console:catalog:query 权限。
    app.include_router(metadata_dictionary.router)
    app.include_router(cfg_profiles.router)
    # 管线模板（设计 2026-12-01 §5.3）：统一管线表的 is_template 行 CRUD。
    # 必须先于 pipe_pipeline 注册：否则 POST /pipeline/templates/validate 会被
    # pipe_pipeline 的 POST /pipeline/{profile}/validate 以 profile="templates" 吃掉。
    app.include_router(pipe_templates.router)
    # 管线编辑器（spec 2026-11-28 §8）：v2 文档草稿生命周期，发布/丢弃仅管理员。
    app.include_router(pipe_pipeline.router)
    app.include_router(bas_instances.router)
    app.include_router(bas_clusters.router)
    # agent 面（spec 2026-11-17 §7.2.1）：register 匿名，heartbeat 用 machine token。
    # 必须在 SPA catch-all 之前注册（C11）。
    app.include_router(ops_agent.router)
    # 机器管理面（spec 2026-11-17 §7.2.2）：M1–M9，console:machine:* 权限码。
    app.include_router(bas_machines.router)

    from app.config import allocator as allocator_settings  # noqa: PLC0415 - 与本函数内既有延迟 import 同层

    # spec §9.2: the hangup proxy is opt-in. Unregistered means the path never
    # reaches a handler — the SPA catch-all is GET-only, so a POST turns into a 405.
    if allocator_settings.webrtc_hangup_enabled:
        app.include_router(bas_instances.hangup_router)
    app.include_router(runtime.router)
    app.include_router(bas_voices.router)
    app.include_router(sessions.router)
    app.include_router(status.router)
    # 参数模板（原型「模板管理」）：查询 operator 可看，写仅管理员。
    app.include_router(cfg_templates.router)
    # 模型/服务注册（Phase A）：模型元数据只读 + 受管字段写；服务 CRUD 仅管理员。
    app.include_router(mdl_models.router)
    app.include_router(mdl_backends.router)
    app.include_router(mdl_providers.router)
    app.include_router(mdl_services.router)
    # 会话工具（原型「工具」页）：启停只要求登录，边界由 service 校验。
    app.include_router(tool_definitions.router)
    # 智能设置（原型 smartPanel）：拉取走机器读权限，分析独立权限码。
    app.include_router(smart_settings.router)
    # 会话记录（对话页「会话记录」面板 + 历史页）：查询 operator 可看，写 operator 可写。
    app.include_router(sess_records.router)
    # S1 spec §10.2: read-only traffic settings snapshot; no write path, no DB, no audit.
    app.include_router(ops_traffic.router)
    # A.15/A.16: read-only side channels; no prefix overlap with anything above.
    app.include_router(logs.router)
    app.include_router(ops_turn_latency.router)
    # W6 KV 探测调试面：历史事件/聚合 + 引擎 state/config 代理（同样只读登录鉴权）。
    app.include_router(ops_kv_probe.router)
    # Token 观测（T1–T5）与 LB 策略/规则（L1–L6）：SPA catch-all 之前（C11）。
    app.include_router(ops_tokens.router)
    app.include_router(ops_lb.router)
    # 全局审计（R5/R6，Task 25）：查询分页 + CSV 导出。
    app.include_router(ops_audit.router)
    # 回调配置面（spec 2026-11-25 §8.4）：查询 operator 可看，写仅管理员。
    app.include_router(cb_callbacks.router)
    # 实时转写 SSE 流（Task 14A）：与 callbacks 同权限码 console:callback:query。
    app.include_router(live_transcripts.router)

    # The demo face is anonymous and unenveloped (A.13), so it goes last among the
    # API groups but still before the SPA catch-all.
    for router in DEMO_ROUTERS:
        app.include_router(router)

    # /v1 反代最后注册：它只开精确路径，不和 /api 抢前缀。
    app.include_router(realtime.router)
    # ASR/TTS/声纹/情感的反代面（spec §5.4）。路径前缀与上面不重叠。
    app.include_router(audio_proxy.router)