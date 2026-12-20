from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from loguru import logger

from app.config import allocator as allocator_settings
from app.config import app as app_settings
from app.config import console as console_settings
from app.config import demo as demo_settings
from app.config import store as config_store
from app.core.errors import ApiError, api_error_handler
from app.core.logging import configure_logging
from app.core.router_registry import register_api_routers
from app.core.spa import mount_spa
from app.db.database import SessionLocal
from app.middleware.request_id import RequestIdMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.services import (
    bootstrap_service,
    identity_service,
    ops_instance_monitor,
    bas_instance_seed,
    metering_service,
    ops_route_log_writer,
    pipe_model_status_service,
    seed_service,
    ops_turn_latency_indexer,
    ops_kv_probe_indexer,
)

configure_logging(app_settings.log_level)

# The console's own API surface, rendered as the info block of /docs.
#
# FastAPI serves the Swagger page from a CDN and boots it with an inline
# <script>, so the security middleware keeps a CSP of its own for the docs
# routes (see middleware/security_headers.py). Everything else on this service
# stays on the strict 'self'-only CSP.
_API_DESCRIPTION = """
控制台后端 HTTP API。

**接口分组**

* `/api/v1/*` —— 管理面，需 `Authorization: Bearer <JWT>`，按 `console:<资源>:<动作>` 权限码鉴权。
* `/api/*` —— 匿名演示面（demo）。
* `/v1/*` —— 对 pipeline 的反向代理：实时语音（WebSocket）、ASR / TTS / 声纹 / 情感。

**通用约定**

* 成功响应统一为 `{"code": 200, "message": "success", "data": ...}`（`/health`、`/api/config` 例外）。
* 失败响应统一为 `{"code": "<机器码>", "message": "<人读说明>", "detail": [], "requestId": "..."}`。
* 本页为 OpenAPI 文档；`/openapi.json` 是同一份 schema 的机器可读版本。
"""


async def _usage_sweeper() -> None:
    """回收静默掉的计量会话（崩了 / 关页没发 beacon）（demo/server.py:227-233）。"""
    while True:
        await asyncio.sleep(metering_service.REAP_AFTER_SEC)
        try:
            await asyncio.to_thread(metering_service.sweep)
        except Exception as exc:  # noqa: BLE001 - 一次 sweep 失败不该杀掉后台任务
            logger.warning("usage sweep failed: {}", exc)


async def _route_log_flush_loop() -> None:
    """Task 18：每 5s 批量落库路由记账；单轮失败不杀任务。"""
    while True:
        await asyncio.sleep(5.0)
        try:
            session = SessionLocal()
            try:
                ops_route_log_writer.flush(session)
            finally:
                session.close()
        except Exception as exc:  # noqa: BLE001 - 记账失败不影响数据面
            logger.warning("route log flush failed: {}", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 参数目录与配置登记表是配置面的地基（2026-12-17 起唯一来源是 console 数据库）：
    # 未播种就继续启动，只会让每个参数接口 503、每次配置读取抛错。这里 fail-closed，
    # 尽早把「先执行播种 SQL」这句话说清楚。
    try:
        from app.config import _schema
        from app.services import catalog_service

        catalog_service.load()
        _schema.items()
    except Exception as exc:  # noqa: BLE001 - 任何目录不可用都拒绝启动
        raise RuntimeError(
            f"console refuses to start: parameter catalog is not available in the database: {exc}"
        ) from exc

    session = SessionLocal()
    try:
        # 配置面（spec 2026-11-17 §4.5）：首次启动把 env 默认值播种进配置表。
        # 必须早于下面所有配置读取（分配器模式、LB 模式、演示面开关），否则
        # 库里改过的值要等到下一次重启才生效。播种失败不挡启动——读路径会
        # 静默回退 env 默认值（设计 §5.1）。
        try:
            seeded = config_store.seed_missing(session)
            if seeded:
                logger.info("config seeded: {} items", len(seeded))
        except Exception as exc:  # noqa: BLE001 - a bad DB must not stop the API from booting
            session.rollback()
            logger.error("config seed skipped: {}", exc)

        # A fresh volume has no account and no registration page, so the image
        # would boot into a console nobody can sign in to. DEFAULT_ADMIN_*
        # seeds one; an empty password leaves the behaviour unchanged.
        try:
            bootstrap_service.ensure_default_admin(session)
        except Exception as exc:  # noqa: BLE001 - a bad DB must not stop the API from booting
            session.rollback()
            logger.error("default admin bootstrap skipped: {}", exc)

        # P1.0: declarative seed is idempotent; a missing/empty path is a no-op.
        try:
            for alert in bas_instance_seed.apply_seed(session):
                logger.warning("instances seed: {}", alert)
        except Exception as exc:  # noqa: BLE001 - a bad seed file must not stop the API
            session.rollback()
            logger.error("instances seed skipped: {}", exc)

        # Model registry seeds: registry snapshot + config templates, first boot only.
        try:
            seeded = seed_service.apply_seeds(session, seed_service.DEFAULT_SEED_DIR)
            if any(seeded[key] for key in ("cards", "backends", "templates", "services", "deployments", "drafts", "pipelineTemplates")):
                logger.info("model registry seeded: {}", seeded)
            # 增量同步种子卡（新增/状态变更，如 sensevoice-large 标未启用）；
            # 只作用于 builtin_seed 来源的行，不动 agent / 用户维护的卡。
            synced = seed_service.sync_model_cards_from_seed(session, seed_service.DEFAULT_SEED_DIR)
            if synced["added"] or synced["updated"]:
                logger.info("model cards synced from seed: added={} updated={}", synced["added"], synced["updated"])
        except Exception as exc:  # noqa: BLE001 - a bad seed file must not stop the API
            session.rollback()
            logger.error("model registry seed skipped: {}", exc)
    finally:
        session.close()

    # 环节状态采集（2026-12-12）：vad/stt/llm/tts 连通性检测并落库，须在启动
    # 完成（yield）前结束。refresh_all 内部已容错重试，外层兜底确保单模型
    # 失败或 DB 异常都不阻断启动。
    try:
        await asyncio.to_thread(pipe_model_status_service.refresh_all, SessionLocal)
    except Exception as exc:  # noqa: BLE001 - 状态采集失败不得阻断启动
        logger.error("model stage status refresh failed: {}", exc)

    # Order matters: the sweeper depends on the metering tables existing (§9.1).
    # The parameter tree is already up; the usage store is bare sqlite3 (D11).
    sweeper: asyncio.Task | None = None
    if demo_settings.limiter_enabled:
        metering_service.init()
        sweeper = asyncio.create_task(_usage_sweeper())

    # A.17's indexer: one background task in this process (console is a single
    # worker), reading the pipeline's own log file. It never blocks a request.
    indexer = asyncio.create_task(ops_turn_latency_indexer.run_forever())

    # W6 KV probe indexer: same cursor/rotation lifecycle, same pipeline log.
    kv_probe_indexer = asyncio.create_task(ops_kv_probe_indexer.run_forever())

    # Task 18：路由记账异步落库（submit 不阻塞选台；周期 flush 批量写）。
    route_flush = asyncio.create_task(_route_log_flush_loop())

    # P1.2: resident instance monitor. Only when the allocator/registry feature
    # is configured — mode "off" with no seed keeps the task from starting.
    monitor: asyncio.Task | None = None
    if allocator_settings.mode != "off" or allocator_settings.seed_path.strip():
        monitor = asyncio.create_task(ops_instance_monitor.run_forever())

    # LB 模式（proxy）：巡检是"先 sleep 再探"（instance_monitor.run_forever），
    # 冷启动的头几秒注册表还是空的 → 选台无候选 → 浏览器握手失败。所以 proxy
    # 模式下启动即探一轮容量与能力，不等那 5s（spec §4.2）。
    if console_settings.lb_mode == "proxy":
        session = SessionLocal()
        try:
            await asyncio.to_thread(ops_instance_monitor.probe_all, session)
            await ops_instance_monitor.probe_capabilities_round()
        except Exception as exc:  # noqa: BLE001 - 探测失败不该挡住启动
            logger.warning("lb startup probe skipped: {}", exc)
            session.rollback()
        finally:
            session.close()

    try:
        yield
    finally:
        if monitor is not None:
            monitor.cancel()
            with suppress(asyncio.CancelledError):
                await monitor
        indexer.cancel()
        with suppress(asyncio.CancelledError):
            await indexer
        kv_probe_indexer.cancel()
        with suppress(asyncio.CancelledError):
            await kv_probe_indexer
        route_flush.cancel()
        with suppress(asyncio.CancelledError):
            await route_flush
        if sweeper is not None:
            sweeper.cancel()
            with suppress(asyncio.CancelledError):
                await sweeper
        # M5: cancel any open engine metric feeds (lazy import avoids cycles).
        with suppress(Exception):
            from app.services import pipe_metrics_service

            await pipe_metrics_service.get_hub().shutdown()


def create_app() -> FastAPI:
    # docs_url/redoc_url/openapi_url used to be None: with them off, /docs fell
    # through to the SPA catch-all, the browser booted the console bundle and the
    # router guard bounced it to /console/login?next=/ — the API reference was
    # unreachable behind the login page. FastAPI registers these three routes
    # inside __init__, i.e. before mount_spa's catch-all, so they win the match.
    app = FastAPI(
        title="s2s-console",
        description=_API_DESCRIPTION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
        max_body_bytes=app_settings.max_body_bytes,
        # A voice upload is capped by its own endpoint (10 MiB), plus multipart
        # overhead; the 2 MiB guard is for JSON payloads. 会话片段上传同理：
        # 片段端点自己把关 8 MiB（CLIP_MAX_BYTES），multipart 再留 1 MiB 余量。
        upload_body_bytes=console_settings.voice_max_bytes + 1024 * 1024,
        # 前缀含 record_id：/api/v1/session-records/{id}/clips 无法精确枚举；
        # save/batch-delete 等子资源 POST 顺带放宽到同一上限（均为已登录写接口，无害）。
        upload_paths=("/api/v1/voices", "/api/v1/session-records/"),
        # 这三条由代理自己把关：限值与错误体（pipeline 风格的 413）必须一致，
        # 中间件的闸会给 console envelope 的 413，两种形状不能混（spec §5.4）。
        exempt_paths=(
            "/v1/audio/transcriptions",
            "/v1/audio/embeddings",
            "/v1/audio/emotion",
        ),
    )
    app.add_middleware(RequestIdMiddleware)
    app.add_exception_handler(ApiError, api_error_handler)

    # OAuth routes are appended by attach(), so this has to happen before
    # mount_spa registers the catch-all; otherwise /oauth/huggingface/login
    # would receive index.html instead of a redirect.
    if demo_settings.auth_enabled:
        identity_service.attach(app)

    # Order matters: every API prefix first, SPA last (spec §10.2.3).
    register_api_routers(app)

    mount_spa(app, console_settings.static_dir)
    return app


app = create_app()
