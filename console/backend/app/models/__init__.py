from app.db.base import Base

from .backend_metric import ParamBackendMetric
from .callbacks import CallbackDeliveryLog, CallbackTarget
from .comments import apply_comments
from .front_setting import ParamFrontSetting
from .lb import ParamLbAffinity, ParamLbRouteLog, ParamLbRule
from .machine import ParamMachine, ParamMachineWorkload
from .machine_command import ParamMachineCommand
from .machine_config import ParamAgentConfigVersion, ParamMachineConfig, ParamMachineDraft
from .model_registry import ParamModelBackend, ParamModelCard, ParamModelReport
from .param_allocator_lease import ParamAllocatorLease
from .pipeline_engine_snapshot import ParamPipelineEngineSnapshot
from .param_audit import ParamAudit
from .param_cluster import ParamCluster
from .param_config import ParamConfig
from .param_draft import ParamDraft
from .param_instance import ParamInstance
from .param_instance_metric import ParamInstanceMetric
from .param_instance_runtime import ParamInstanceRuntime
from .param_proxy_metric import ParamProxyMetric
from .param_user import ParamUser
from .param_version import ParamVersion
from .pipeline_draft import PipelineDraft
from .pipeline_turn_event import PipelineTurnEvent
from .release import ParamRelease
from .service_registry import ParamModelDeployment, ParamServiceRegistry
from .session_record import ParamSessionClip, ParamSessionMessage, ParamSessionRecord
from .template import ParamTemplate
from .tool import CalendarEvent, ConsoleTool
from .token_metric import ParamTokenMetric
from .turn_latency import TurnLatencyRow
from .voice import Voice

__all__ = [
    "CallbackDeliveryLog",
    "CallbackTarget",
    "CalendarEvent",
    "ConsoleTool",
    "ParamAgentConfigVersion",
    "ParamAllocatorLease",
    "ParamBackendMetric",
    "ParamAudit",
    "ParamCluster",
    "ParamConfig",
    "ParamDraft",
    "ParamFrontSetting",
    "ParamInstance",
    "ParamInstanceMetric",
    "ParamInstanceRuntime",
    "ParamLbAffinity",
    "ParamLbRouteLog",
    "ParamLbRule",
    "ParamMachine",
    "ParamMachineCommand",
    "ParamMachineConfig",
    "ParamMachineDraft",
    "ParamMachineWorkload",
    "ParamModelBackend",
    "ParamModelCard",
    "ParamModelDeployment",
    "ParamModelReport",
    "ParamPipelineEngineSnapshot",
    "ParamProxyMetric",
    "ParamRelease",
    "ParamSessionClip",
    "ParamSessionMessage",
    "ParamSessionRecord",
    "ParamServiceRegistry",
    "ParamTemplate",
    "ParamTokenMetric",
    "ParamUser",
    "ParamVersion",
    "PipelineDraft",
    "PipelineTurnEvent",
    "TurnLatencyRow",
    "Voice",
]

# 所有模型类注册完成后，把中文注释挂到 Table/Column.comment：
# create_all（测试/新库）与 Alembic autogenerate 都会带上，且与 0007 迁移同源。
apply_comments(Base.metadata)
