"""parameter-catalog 元数据表（2026-12-07）。

两张表，职责分离（延续 cfg_config / pipe_pipeline / cfg_template 的已有口径）：

- meta_catalog_entry：parameters 段的 228 条 pipeline 引擎参数元数据。
  按 (stage, backend, name) 唯一——同一 key 可被多个后端定义不同默认值
  （llm.model_name 在 openai_compatible 与 qwen3 下默认值不同）。
- meta_catalog_console_entry：console_parameters 段的 58 条控制台配置项元数据。
  按 (stage, name) 唯一——控制台配置不存在后端变体。

都不建 FK：catalog 是 immutable source-of-truth，其它表引用它只是"知道有
这个参数"，不需要级联删除或约束保护；与 0009 迁移的"都不建 FK"口径一致。

Revision ID: 0044_meta_catalog
Revises: 0043_widen_provider_apikey
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0044_meta_catalog"
down_revision = "0043_widen_provider_apikey"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── meta_catalog_entry（parameters 段，pipeline 引擎参数）──────
    op.create_table(
        "meta_catalog_entry",
        sa.Column("id", sa.Integer(), primary_key=True),
        # schema 版本锚点（未来 catalog schema 升级时可并排存 v1/v2 方便对照）
        sa.Column("catalog_version", sa.String(32), server_default="s2s-parameter-catalog-v1", nullable=False),
        # 运行阶段：client / deploy / env / llm / runtime / server / stt / tts / vad
        sa.Column("stage", sa.String(32), nullable=False),
        # 后端实现（可空 = 通用/引擎内置）：openai_compatible / qwen3 / voxcpm2 / kokoro / ...
        sa.Column("backend", sa.String(64), nullable=True),
        # 参数名（key = stage 拼接 name）
        sa.Column("name", sa.String(128), nullable=False),
        # 值类型：string / integer / float / boolean / array / object / fixed / list
        sa.Column("param_type", sa.String(16), nullable=False),
        # 默认值（JSON 序列化；null/false/空列表等原样保留）
        sa.Column("default_value", sa.Text(), nullable=True),
        # 取值域；空列表 = 无约束
        sa.Column("choices_json", sa.JSON(), server_default="[]", nullable=False),
        # 是否必填
        sa.Column("is_required", sa.Boolean(), server_default=sa.false(), nullable=False),
        # 值来源优先级链：["yaml","env","default"] / ["code"] / ["compose_file"] / ...
        sa.Column("source_priority", sa.JSON(), server_default="[]", nullable=False),
        # 生效时机：startup（重启才生效）/ hot（热更）/ both
        sa.Column("effect", sa.String(16), nullable=False),
        # 前端可见性分层：basic / advanced / expert / ops
        sa.Column("exposure", sa.String(16), nullable=False),
        # 影响范围：session / pipeline / platform / container / process
        sa.Column("impact", sa.String(32), server_default="", nullable=False),
        # 变更成本：seconds / restart / minutes
        sa.Column("change_cost", sa.String(32), server_default="", nullable=False),
        # 风险说明
        sa.Column("risk", sa.Text(), nullable=True),
        # 代码锚点（文件路径:类名.字段名）
        sa.Column("source_ref", sa.String(255), server_default="", nullable=False),
        # 面向人的简短说明（"what"）
        sa.Column("what", sa.String(255), server_default="", nullable=False),
        # 作用域标签（client / container / session / global ...）
        sa.Column("scope", sa.String(32), server_default="", nullable=False),
        # 产品基线（可选字段，允许为 null）
        sa.Column("product_baseline", sa.JSON(), nullable=True),
        # 锚点别名（与 source_ref 同义的冗余字段）
        sa.Column("anchor", sa.String(255), server_default="", nullable=False),
        # 生成元信息（catalog 文件头的 generated_from / generated_at）
        sa.Column("generated_from", sa.String(64), server_default="", nullable=False),
        sa.Column("generated_at", sa.String(16), server_default="", nullable=False),
        # 审计：catalog 本身是只读元数据，created_at 标记"入库时刻"而非变更时刻
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        # 唯一键：(stage, backend, name)——backend 可空，允许同一 stage 下
        # "通用"条目与特定后端条目并存。
        sa.UniqueConstraint(
            "stage", "backend", "name",
            name="uq_meta_catalog_entry_stage_backend_name",
        ),
    )
    # 索引：按 stage / exposure / backend 检索最常见
    op.create_index("ix_meta_catalog_entry_stage", "meta_catalog_entry", ["stage"])
    op.create_index("ix_meta_catalog_entry_exposure", "meta_catalog_entry", ["exposure"])
    op.create_index("ix_meta_catalog_entry_backend", "meta_catalog_entry", ["backend"])

    # ── meta_catalog_console_entry（console_parameters 段，控制台配置）───
    op.create_table(
        "meta_catalog_console_entry",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("catalog_version", sa.String(32), server_default="s2s-parameter-catalog-v1", nullable=False),
        # 配置分区：allocator / console / demo / app / bootstrap
        sa.Column("stage", sa.String(32), nullable=False),
        # 配置名（key = stage 拼接 name）
        sa.Column("name", sa.String(128), nullable=False),
        # pydantic-settings 实际读取的环境变量名（必填——没有它播种与兜底都读不到）
        sa.Column("env_name", sa.String(64), nullable=False),
        # 值类型：string / integer / float / boolean（console 段不会有 array/object/fixed）
        sa.Column("param_type", sa.String(16), nullable=False),
        # 取值域；空列表 = 无约束
        sa.Column("choices_json", sa.JSON(), server_default="[]", nullable=False),
        # 数值约束（仅对 integer/float 有效；string/boolean 为 null）
        sa.Column("minimum", sa.Float(), nullable=True),
        sa.Column("maximum", sa.Float(), nullable=True),
        # 是否必填
        sa.Column("is_required", sa.Boolean(), server_default=sa.false(), nullable=False),
        # 值来源优先级：["db","env","default"]（控制台配置走 ConfigStore 的三级链）
        sa.Column("source_priority", sa.JSON(), server_default="[]", nullable=False),
        # 生效时机：startup = 控制台启动期语义（巡检任务、路由注册）改完需重启控制台
        sa.Column("effect", sa.String(16), nullable=False),
        # 前端可见性分层（同 parameters 段）
        sa.Column("exposure", sa.String(16), nullable=False),
        # 影响范围：platform / pipeline / session / process
        sa.Column("impact", sa.String(32), server_default="", nullable=False),
        # 变更成本：seconds（热更）/ restart / minutes
        sa.Column("change_cost", sa.String(32), server_default="", nullable=False),
        # 风险说明
        sa.Column("risk", sa.Text(), nullable=True),
        # 代码锚点（文件路径:类名.字段名，必须能被 validate_catalog_schema.py 解析）
        sa.Column("source_ref", sa.String(255), server_default="", nullable=False),
        # 面向人的简短说明
        sa.Column("what", sa.String(255), server_default="", nullable=False),
        # 审计
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        # 唯一键：(stage, name)——控制台配置无后端变体
        sa.UniqueConstraint("stage", "name", name="uq_meta_catalog_console_entry_stage_name"),
    )
    # 索引：按 stage / env_name 检索；env_name 是 ConfigStore 播种的实际读取键
    op.create_index("ix_meta_catalog_console_entry_stage", "meta_catalog_console_entry", ["stage"])
    op.create_index("ix_meta_catalog_console_entry_env", "meta_catalog_console_entry", ["env_name"])


def downgrade() -> None:
    op.drop_index("ix_meta_catalog_console_entry_env", table_name="meta_catalog_console_entry")
    op.drop_index("ix_meta_catalog_console_entry_stage", table_name="meta_catalog_console_entry")
    op.drop_table("meta_catalog_console_entry")

    op.drop_index("ix_meta_catalog_entry_backend", table_name="meta_catalog_entry")
    op.drop_index("ix_meta_catalog_entry_exposure", table_name="meta_catalog_entry")
    op.drop_index("ix_meta_catalog_entry_stage", table_name="meta_catalog_entry")
    op.drop_table("meta_catalog_entry")
