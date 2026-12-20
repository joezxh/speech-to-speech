"""管线环节连通状态采集（设计 2026-12-12）。

控制台启动期对 vad、ASR（内部 kind=stt）、LLM、TTS 四环节做独立连通性
检测，结果落库到 ``pipe_pipeline_model.status``（online/offline），供前端
模板工作台展示。

判定口径（与 capability_probe 一致）：

- 未配置模型（model_id 为空）→ offline；
- 模型卡片不存在 → offline（模型不存在）；
- 模型卡片关联的部署（mdl_deployment.model_card_id）所对应注册服务的
  endpoint 为 http(s) 者发起 GET：收到**任意 HTTP 响应**（含 4xx/5xx）即
  视为可连通 → online；
- 同一批部署中 agent_state == "online" → online；
- 均无证据 → offline。

容错约束：各模型检测独立执行，单个失败不影响其他检测与应用启动；
持久化带重试，最终失败仅记日志，绝不向外抛异常。非四环节的行
（如 voiceprint）不改写 status。
"""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx
from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mdl_service import MdlDeployment, MdlService
from app.models.pipe_binding import CfgPipelineTemplateModel
from app.repositories import mdl_registry_repository

#: 纳入采集的四个环节 kind（ASR 在模型体系中对应 stt）。
STAGE_KINDS = ("vad", "stt", "llm", "tts")
STATUS_ONLINE = "online"
STATUS_OFFLINE = "offline"

#: 单个端点探测超时（秒）。启动期同步采集，超时从紧。
PROBE_TIMEOUT_S = 3.0


def _probe_model(session: Session, model_id: str, cache: dict[str, bool]) -> bool:
    """单模型连通性。任何内部异常都按 False（offline）处理，不向外抛。"""
    if model_id in cache:
        return cache[model_id]
    result = False
    try:
        card = mdl_registry_repository.get_card(session, model_id)
        if card is not None:
            # 模型关系已下沉到 mdl_deployment：join 出该卡片对应的服务实例。
            linked = session.execute(
                select(MdlService, MdlDeployment)
                .join(MdlDeployment, MdlDeployment.service_id == MdlService.service_id)
                .where(MdlDeployment.model_card_id == model_id)
            ).all()
            for svc, dep in linked:
                endpoint = (svc.endpoint or "").strip()
                if endpoint.startswith(("http://", "https://")):
                    try:
                        with httpx.Client(timeout=PROBE_TIMEOUT_S) as client:
                            client.get(endpoint)
                        # 任意 HTTP 响应（含 4xx/5xx）都算路由存在、可连通。
                        result = True
                        break
                    except httpx.HTTPError:
                        continue  # 传输层失败，继续下一证据
                if dep.agent_state == STATUS_ONLINE:
                    result = True
                    break
    except Exception as exc:  # noqa: BLE001 - 探测失败等价于 offline
        logger.warning("model stage probe failed for {}: {}", model_id, exc)
        result = False
    cache[model_id] = result
    return result


def _refresh_once(session: Session, cache: dict[str, bool]) -> dict[str, int]:
    """一轮采集：遍历全部绑定行，按判定口径写 status 后提交。"""
    counts = {STATUS_ONLINE: 0, STATUS_OFFLINE: 0}
    rows = session.scalars(select(CfgPipelineTemplateModel).order_by(CfgPipelineTemplateModel.id)).all()
    for mr in rows:
        try:
            if mr.kind not in STAGE_KINDS:
                continue  # 非四环节行不改写
            if not mr.model_id:
                new_status = STATUS_OFFLINE  # 未配置 → offline
            elif _probe_model(session, mr.model_id, cache):
                new_status = STATUS_ONLINE
            else:
                new_status = STATUS_OFFLINE
            if mr.status != new_status:
                mr.status = new_status
            counts[new_status] += 1
        except Exception as exc:  # noqa: BLE001 - 单行异常不影响其他行
            logger.warning("model stage status row {} skipped: {}", getattr(mr, "id", "?"), exc)
    session.commit()
    return counts


def refresh_all(
    session_factory: Callable[[], Session],
    *,
    retries: int = 3,
    retry_delay_s: float = 1.0,
) -> dict[str, int]:
    """采集并持久化四环节连通状态；全程容错，绝不向外抛异常。

    每次尝试开独立 session；提交失败回滚后重试，最终失败仅记日志。
    返回 ``{"online": n, "offline": m}`` 计数；最终失败返回空 dict。
    """
    cache: dict[str, bool] = {}
    for attempt in range(1, retries + 1):
        session: Session | None = None
        try:
            session = session_factory()
            return _refresh_once(session, cache)
        except Exception as exc:  # noqa: BLE001 - 采集失败不得阻断启动
            if session is not None:
                try:
                    session.rollback()
                except Exception:  # noqa: BLE001 - rollback 失败无需再处理
                    pass
            if attempt < retries:
                logger.warning(
                    "model stage status refresh failed (attempt {}/{}): {}", attempt, retries, exc
                )
                time.sleep(retry_delay_s)
            else:
                logger.error(
                    "model stage status refresh gave up after {} attempts: {}", retries, exc
                )
        finally:
            if session is not None:
                try:
                    session.close()
                except Exception:  # noqa: BLE001 - close 失败无需再处理
                    pass
    return {}