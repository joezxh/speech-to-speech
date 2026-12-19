from app.db.base import Base

from .bas_cluster import BasCluster
from .bas_instance import BasInstance
from .bas_machine import BasMachine, OpsWorkload
from .bas_user import BasUser
from .bas_voice import BasVoice
from .cb_callback import CbDeliveryLog, CbTarget
from .cfg_config import CfgConfig
from .cfg_front_setting import CfgFrontSetting
from .cfg_machine_config import CfgAgentConfigVersion, CfgMachineDraft, CfgMachineValue
from .cfg_profile_doc import CfgProfileDoc
from .cfg_template import CfgTemplate
from .deploy_agent_sync_run import DeployAgentSyncRun
from .comments import apply_comments
from .meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry
from .mdl_registry import MdlBackend, MdlCard, MdlProvider
from .mdl_service import MdlDeployment, MdlService
from .ops_audit import OpsAudit
from .ops_backend_metric import OpsBackendMetric
from .ops_instance_metric import OpsInstanceMetric
from .ops_instance_runtime import OpsInstanceRuntime
from .ops_lb import OpsLbAffinity, OpsLbRouteLog, OpsLbRule
from .ops_machine_command import OpsMachineCommand
from .ops_proxy_metric import OpsProxyMetric
from .ops_token_metric import OpsTokenMetric
from .ops_turn_latency import OpsTurnLatency
from .ops_allocator_lease import OpsAllocatorLease
from .pipe_binding import PipePipelineModel, PipePipelineService
from .pipe_engine_snapshot import PipeEngineSnapshot
from .pipe_pipeline import PipePipeline
from .pipe_turn_event import PipeTurnEvent
from .sess_record import SessClip, SessMessage, SessRecord
from .tool_definition import ToolCalendarEvent, ToolDefinition

__all__ = [
    "BasCluster",
    "BasInstance",
    "BasMachine",
    "BasUser",
    "BasVoice",
    "CbDeliveryLog",
    "CbTarget",
    "CfgAgentConfigVersion",
    "CfgConfig",
    "CfgFrontSetting",
    "CfgMachineDraft",
    "CfgMachineValue",
    "CfgProfileDoc",
    "CfgTemplate",
    "DeployAgentSyncRun",
    "MetaCatalogConsoleEntry",
    "MetaCatalogEntry",
    "MdlBackend",
    "MdlCard",
    "MdlDeployment",
    "MdlService",
    "OpsAllocatorLease",
    "OpsAudit",
    "OpsBackendMetric",
    "OpsInstanceMetric",
    "OpsInstanceRuntime",
    "OpsLbAffinity",
    "OpsLbRouteLog",
    "OpsLbRule",
    "OpsMachineCommand",
    "OpsProxyMetric",
    "OpsTokenMetric",
    "OpsTurnLatency",
    "OpsWorkload",
    "PipeEngineSnapshot",
    "PipePipeline",
    "PipePipelineModel",
    "PipePipelineService",
    "PipeTurnEvent",
    "SessClip",
    "SessMessage",
    "SessRecord",
    "ToolCalendarEvent",
    "ToolDefinition",
]

# 所有模型类注册完成后，把中文注释挂到 Table/Column.comment：
# create_all（测试/新库）与 Alembic autogenerate 都会带上，且与 0007 迁移同源。
apply_comments(Base.metadata)