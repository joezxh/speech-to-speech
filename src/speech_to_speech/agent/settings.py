"""agent 进程设置：全部走 unified_settings（§5.2；本机声明文件 agent.yaml 由 collectors 读取）。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from speech_to_speech.unified_settings import get_settings

HEARTBEAT_DEFAULT_S = 15
_REPO_ROOT = Path(__file__).resolve().parents[3]


def _local_config(name: str, default: str = "") -> str:
    path = _REPO_ROOT / "config" / name
    return str(path) if path.is_file() else default


@dataclass
class AgentSettings:
    console_url: str
    register_code: str
    token_file: str
    machine_id: str
    heartbeat_s: int = HEARTBEAT_DEFAULT_S
    # 本机 pipeline 日志与目标配置的落点（pipeline-node 形态；workload-node 无日志）。
    pipeline_log: str = "/var/log/supervisor/pipeline-stdout.log"
    target_yaml: str = ""
    # 目标 `.env` 落点（2026-12-17）：console 把 env 绑定参数（API_KEY/BASE_URL 等）
    # 渲染成全文随配置一起下发，agent 原子替换。默认与 target_yaml 同名不同后缀
    # （`/app/config/prod.yaml` → `/app/config/prod.env`），与 compose env_file 一致。
    target_env: str = ""
    # supervisor 的 unix socket（start 类参数重启 pipeline 用）。
    supervisor_socket: str = "/run/s2s-console/supervisor.sock"
    supervisor_program: str = "pipeline"
    # 本机声明文件：负载清单与 effects 映射的来源（§5.3.3）。
    declaration_file: str = "/app/config/agent.yaml"
    # 构建期生成的 compose 声明清单（容器内读不到 compose 文件本身）。
    deployment_manifest: str = "/app/config/deployment-manifest.json"
    container_log_max_lines: int = 500

    @classmethod
    def from_env(cls) -> "AgentSettings":
        s = get_settings()
        target_yaml = s.get_str("runtime.agent.target_yaml") or _local_config("prod.yaml")
        target_env = s.get_str("runtime.agent.target_env") or (
            str(Path(target_yaml).with_suffix(".env")) if target_yaml else ""
        )
        return cls(
            console_url=s.get_str("runtime.agent.console_url", "").rstrip("/"),
            register_code=s.get_str("runtime.agent.register_code", ""),
            token_file=s.get_str("runtime.agent.token_file", "/run/s2s-agent/token"),
            machine_id=s.get_str("runtime.agent.machine_id", ""),
            heartbeat_s=int(s.get_str("runtime.agent.heartbeat_s", str(HEARTBEAT_DEFAULT_S))),
            pipeline_log=s.get_str("runtime.agent.pipeline_log", cls.pipeline_log),
            target_yaml=target_yaml,
            target_env=target_env,
            supervisor_socket=s.get_str(
                "runtime.agent.supervisor_socket", cls.supervisor_socket
            ),
            supervisor_program=s.get_str("runtime.agent.supervisor_program", "pipeline"),
            declaration_file=s.get_str("runtime.agent.declaration_file") or (
                str(_REPO_ROOT / ".run" / "agent.yaml")
                if (_REPO_ROOT / ".run" / "agent.yaml").is_file()
                else cls.declaration_file
            ),
            deployment_manifest=s.get_str("runtime.agent.deployment_manifest")
            or _local_config("deployment-manifest.json", cls.deployment_manifest),
            container_log_max_lines=int(
                s.get_str(
                    "runtime.agent.log_max_lines", str(cls.container_log_max_lines)
                )
            ),
        )
