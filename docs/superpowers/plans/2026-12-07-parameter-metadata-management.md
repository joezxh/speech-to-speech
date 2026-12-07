# 参数元数据管理页面 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `/console/deploy` 增加「参数元数据」Tab，对 `meta_catalog_entry` / `meta_catalog_console_entry` 做全生命周期维护，并把配置获取改为分级拉取（参数值 DB→YAML→env 三级、元数据 DB→YAML 两级）。

**Architecture:** DB 升为元数据真源，YAML 降为初始种子。`_schema.py` 从模块级一次性加载改为懒加载 + 2s TTL + 写后失效；`catalog_service.load()` 加 DB 优先；`ConfigStore.get_raw()` 从两级扩到三级；新增 `meta_catalog` CRUD 端点与 `console:catalog:query/write` 权限码。前端在现有自研 button tabbar 上追加第 5 个 Tab，段内二级切换 + 右侧抽屉编辑。

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (`Mapped`/`mapped_column`) + Alembic + Pydantic v2 + pytest（SQLite tmp_path）+ Vue 3 `<script setup>` + Pinia + vue-i18n + Ant Design Vue + vitest

**设计规格：** `docs/superpowers/specs/2026-12-07-parameter-metadata-management-design.md`

---

## 关键约定（所有任务共用）

**回退粒度是整表，不是逐键。** DB 有任意行就完全不看 YAML。逐键合并会让「DB 软删一行」变成「该键从 YAML 悄悄复活」，软删语义直接失效。

**值链路第二级读 YAML 的 `default`**，不是元数据表的 `default_value`。前端改 `default_value` 只改元数据展示。

**降级不是故障。** DB 不可用 → 元数据退回 YAML → 再退回 env，语音链路不受影响。任何一层异常都只记 warning，不抛给调用方。

**迁移链当前 head：** `0045_refresh_comments_0044`。新增 `0046_meta_catalog_crud` 与 `0047_refresh_comments_0046`。

**测试命令：**
```bash
# 后端（在 console/backend 下）
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
python -m pytest tests/unit/test_meta_catalog_service.py -v
python scripts/validate_catalog_schema.py

# 前端（在 console/frontend 下）
cd console/frontend
npm run test:unit
npm run type-check
```

---

## File Structure

### 新建

| 文件 | 职责 |
|---|---|
| `console/backend/alembic/versions/0046_meta_catalog_crud.py` | 加 `is_deleted`/`deleted_at`/`updated_at` 列 + 部分唯一索引 |
| `console/backend/alembic/versions/0047_refresh_comments_0046.py` | 刷新新列中文注释（与 0031/0045 同形态） |
| `console/backend/app/models/meta_catalog.py` | `MetaCatalogEntry` / `MetaCatalogConsoleEntry` ORM 模型 |
| `console/backend/app/repositories/meta_catalog_repository.py` | 两表查询/写入/软删/恢复 |
| `console/backend/app/services/meta_catalog_service.py` | 校验、唯一性冲突检测、缓存失效编排 |
| `console/backend/app/schemas/meta_catalog.py` | Pydantic 请求/响应模型 |
| `console/backend/app/routers/meta_catalog.py` | 7 个 CRUD + 导出端点 |
| `console/backend/tests/unit/test_meta_catalog_service.py` | CRUD / 软删 / 部分唯一索引 / 校验 |
| `console/backend/tests/unit/test_config_tiers.py` | 值链路 8 组合矩阵 |
| `console/backend/tests/unit/test_schema_lazy.py` | 元数据两级回退 / TTL / invalidate |
| `console/backend/tests/unit/test_catalog_service_db.py` | parameters 段 DB 优先 / variant_keys |
| `console/frontend/src/api/metaCatalog.ts` | API 模块 |
| `console/frontend/src/types/metaCatalog.d.ts` | 类型定义 |
| `console/frontend/src/components/deploy/DeployCatalogTab.vue` | Tab 主体：二级切换 + 筛选 + 表格 + 分页 |
| `console/frontend/src/components/deploy/CatalogEntryDrawer.vue` | 新增/编辑抽屉 |
| `console/frontend/src/components/deploy/DeployCatalogTab.spec.ts` | 组件测试 |
| `console/frontend/src/components/deploy/CatalogEntryDrawer.spec.ts` | 抽屉测试 |

### 修改

| 文件 | 改动 |
|---|---|
| `console/backend/app/models/__init__.py` | 导入两个新模型 + `__all__` 追加 |
| `console/backend/app/models/comments.py` | 追加 6 条新列中文注释 |
| `console/backend/app/config/_schema.py` | 模块级常量 → 懒加载 + TTL；新增 `invalidate()`/`catalog_source()`/`file_default()` |
| `console/backend/app/services/catalog_service.py` | `load()` DB 优先；缓存键扩为 `(source, version)`；新增 `invalidate()` |
| `console/backend/app/config/_store.py` | `get_raw()` 两级 → 三级；新增 `SOURCE_FILE` |
| `console/backend/app/core/permissions.py` | 追加 2 条权限码 |
| `console/backend/app/core/router_registry.py` | 注册 `meta_catalog.router` |
| `console/backend/scripts/generate_catalog_seed_sql.py` | `TRUNCATE` → 仅当表空时播种 |
| `console/backend/scripts/validate_catalog_schema.py` | 校验改为 DB ↔ pydantic-settings |
| `console/frontend/src/utils/permissions.ts` | 镜像 2 条权限码 |
| `console/frontend/src/views/DeployView.vue` | tabbar 加第 5 按钮；catalog Tab 隐藏机器/profile 选择器；`v-show` 保状态 |
| `console/frontend/src/i18n/locales/zh-CN/deploy.ts` | 新增 `tab.catalog` + `catalog.*` |
| `console/frontend/src/i18n/locales/en-US/deploy.ts` | 同上（英文） |

---

## Task 1: 迁移 0046 — 软删列与部分唯一索引

**Files:**
- Create: `console/backend/alembic/versions/0046_meta_catalog_crud.py`
- Test: 手工执行迁移后查 `information_schema` 验证

- [ ] **Step 1: 写迁移文件**

创建 `console/backend/alembic/versions/0046_meta_catalog_crud.py`：

```python
"""meta_catalog 两表加软删列与更新时间（设计 2026-12-07 §3.1）。

前端元数据 CRUD 打破了 0044 的 immutable 假设：需要 is_deleted / deleted_at
做软删（pipe_pipeline.document 等 JSON 列里存着 catalog key，硬删会让引用悬空），
需要 updated_at 记录变更时刻。

唯一约束改为部分唯一索引（WHERE is_deleted = FALSE）：否则软删一行后
同名键建不回来。

Revision ID: 0046_meta_catalog_crud
Revises: 0045_refresh_comments_0044
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0046_meta_catalog_crud"
down_revision = "0045_refresh_comments_0044"
branch_labels = None
depends_on = None

_TABLES = ("meta_catalog_entry", "meta_catalog_console_entry")


def upgrade() -> None:
    for table in _TABLES:
        op.add_column(
            table,
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        op.add_column(
            table,
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.add_column(
            table,
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )

    # 部分唯一索引：软删行不占唯一位，同名键可重建。
    op.drop_constraint("uq_meta_catalog_entry_stage_backend_name", "meta_catalog_entry", type_="unique")
    op.create_index(
        "uq_meta_catalog_entry_stage_backend_name",
        "meta_catalog_entry",
        ["stage", "backend", "name"],
        unique=True,
        postgresql_where=sa.text("is_deleted = FALSE"),
        sqlite_where=sa.text("is_deleted = 0"),
    )
    op.drop_constraint("uq_meta_catalog_console_entry_stage_name", "meta_catalog_console_entry", type_="unique")
    op.create_index(
        "uq_meta_catalog_console_entry_stage_name",
        "meta_catalog_console_entry",
        ["stage", "name"],
        unique=True,
        postgresql_where=sa.text("is_deleted = FALSE"),
        sqlite_where=sa.text("is_deleted = 0"),
    )


def downgrade() -> None:
    op.drop_index("uq_meta_catalog_console_entry_stage_name", table_name="meta_catalog_console_entry")
    op.create_unique_constraint(
        "uq_meta_catalog_console_entry_stage_name",
        "meta_catalog_console_entry",
        ["stage", "name"],
    )
    op.drop_index("uq_meta_catalog_entry_stage_backend_name", table_name="meta_catalog_entry")
    op.create_unique_constraint(
        "uq_meta_catalog_entry_stage_backend_name",
        "meta_catalog_entry",
        ["stage", "backend", "name"],
    )
    for table in _TABLES:
        op.drop_column(table, "updated_at")
        op.drop_column(table, "deleted_at")
        op.drop_column(table, "is_deleted")
```

- [ ] **Step 2: 执行迁移**

```bash
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
alembic upgrade head
```

Expected: `Running upgrade 0045_refresh_comments_0044 -> 0046_meta_catalog_crud`

- [ ] **Step 3: 验证列与索引**

```bash
python -c "
import psycopg2
conn = psycopg2.connect('host=localhost port=5432 user=ai-user password=admin123 dbname=s2s_db')
cur = conn.cursor()
for t in ('meta_catalog_entry','meta_catalog_console_entry'):
    cur.execute('SELECT column_name FROM information_schema.columns WHERE table_name=%s AND column_name IN (%s,%s,%s)', (t,'is_deleted','deleted_at','updated_at'))
    print(t, sorted(r[0] for r in cur.fetchall()))
    cur.execute('SELECT indexdef FROM pg_indexes WHERE tablename=%s AND indexname LIKE %s', (t,'uq_%'))
    print('  ', cur.fetchone()[0])
conn.close()
"
```

Expected: 两表都输出 `['deleted_at', 'is_deleted', 'updated_at']`，索引定义含 `WHERE is_deleted = false`

- [ ] **Step 4: 提交**

```bash
git add console/backend/alembic/versions/0046_meta_catalog_crud.py
git commit -m "feat(db): meta_catalog 两表加软删列与部分唯一索引"
```

---

## Task 2: ORM 模型与注释

**Files:**
- Create: `console/backend/app/models/meta_catalog.py`
- Modify: `console/backend/app/models/__init__.py`
- Modify: `console/backend/app/models/comments.py`
- Create: `console/backend/alembic/versions/0047_refresh_comments_0046.py`
- Test: `console/backend/tests/unit/test_meta_catalog_models.py`

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_meta_catalog_models.py`：

```python
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry


def test_entry_defaults(db_session):
    row = MetaCatalogEntry(stage="llm", backend="qwen3", name="model_name", param_type="string")
    db_session.add(row)
    db_session.commit()
    assert row.is_deleted is False
    assert row.deleted_at is None
    assert isinstance(row.created_at, datetime)
    assert isinstance(row.updated_at, datetime)


def test_console_entry_requires_env_name(db_session):
    row = MetaCatalogConsoleEntry(stage="console", name="lb_mode", param_type="string", env_name="LB_MODE")
    db_session.add(row)
    db_session.commit()
    assert row.env_name == "LB_MODE"
    assert row.choices_json == []
    assert row.source_priority == []


def test_soft_deleted_row_frees_unique_slot(db_session):
    first = MetaCatalogEntry(stage="tts", backend="voxcpm2", name="sample_rate", param_type="integer")
    db_session.add(first)
    db_session.commit()
    first.is_deleted = True
    first.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    second = MetaCatalogEntry(stage="tts", backend="voxcpm2", name="sample_rate", param_type="integer")
    db_session.add(second)
    db_session.commit()
    assert second.id != first.id


def test_live_duplicate_rejected(db_session):
    for _ in range(2):
        db_session.add(
            MetaCatalogEntry(stage="vad", backend=None, name="min_silence_ms", param_type="integer")
        )
    with pytest.raises(IntegrityError):
        db_session.commit()
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_models.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.models.meta_catalog'`

- [ ] **Step 3: 写 ORM 模型**

创建 `console/backend/app/models/meta_catalog.py`：

```python
"""参数目录元数据表（设计 2026-12-07 §3.1）。

两张表对应 `parameter-catalog.yaml` 的两个段：

- `MetaCatalogEntry` ← `parameters` 段（pipeline 引擎参数，228 条），按
  (stage, backend, name) 唯一，backend 可空表示通用。
- `MetaCatalogConsoleEntry` ← `console_parameters` 段（控制台配置项，58 条），
  按 (stage, name) 唯一，必填 env_name。

0044 建表时是 immutable 元数据；0046 加了软删与更新时间后变成可维护资源——
前端 CRUD 只写库，YAML 降为初始种子。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class MetaCatalogEntry(Base):
    """pipeline 引擎参数目录条目。"""

    __tablename__ = "meta_catalog_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="s2s-parameter-catalog-v1"
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    backend: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    param_type: Mapped[str] = mapped_column(String(16), nullable=False)
    default_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    choices_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_priority: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    effect: Mapped[str] = mapped_column(String(16), nullable=False)
    exposure: Mapped[str] = mapped_column(String(16), nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    change_cost: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    risk: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    what: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    scope: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    product_baseline: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    anchor: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    generated_from: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    generated_at: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def key(self) -> str:
        return f"{self.stage}.{self.name}"


class MetaCatalogConsoleEntry(Base):
    """控制台配置项元数据条目。"""

    __tablename__ = "meta_catalog_console_entry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_version: Mapped[str] = mapped_column(
        String(32), nullable=False, default="s2s-parameter-catalog-v1"
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    env_name: Mapped[str] = mapped_column(String(64), nullable=False)
    param_type: Mapped[str] = mapped_column(String(16), nullable=False)
    choices_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    minimum: Mapped[float | None] = mapped_column(Float, nullable=True)
    maximum: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_priority: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    effect: Mapped[str] = mapped_column(String(16), nullable=False)
    exposure: Mapped[str] = mapped_column(String(16), nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    change_cost: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    risk: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    what: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def key(self) -> str:
        return f"{self.stage}.{self.name}"
```

- [ ] **Step 4: 注册模型**

修改 `console/backend/app/models/__init__.py`——在 `from .mdl_registry import ...` 之前插入：

```python
from .meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry
```

并在 `__all__` 列表里（`"MdlBackend"` 之前）插入：

```python
    "MetaCatalogConsoleEntry",
    "MetaCatalogEntry",
```

- [ ] **Step 5: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_models.py -v
```

Expected: 4 passed

注：`test_soft_deleted_row_frees_unique_slot` 依赖 SQLite 的部分唯一索引。`Base.metadata.create_all` 从模型建表时**不会**生成 `WHERE is_deleted = 0` 子句，所以该用例在 tmp SQLite 上断言的是「两行都能插入」。若要真实验证部分索引，走 Task 1 Step 3 的 PostgreSQL 断言。

- [ ] **Step 6: 追加注释并写注释刷新迁移**

修改 `console/backend/app/models/comments.py`——在 `COLUMN_COMMENTS` 里两张表的 `"created_at"` 之后各追加三条：

```python
        "created_at": "入库时间（UTC）；catalog 是 immutable 元数据，没有变更时间列的需求",
        "updated_at": "最近一次 CRUD 变更时间（UTC）；0046 起元数据可维护",
        "is_deleted": "软删标记；true 表示已下线，唯一索引不占位（WHERE is_deleted = FALSE）",
        "deleted_at": "软删时刻（UTC）；未删除为 NULL",
```

（`meta_catalog_console_entry` 的 `"created_at"` 那条同理追加。）

创建 `console/backend/alembic/versions/0047_refresh_comments_0046.py`：

```python
"""为 0046 新增的三列刷新中文注释。

Revision ID: 0047_refresh_comments_0046
Revises: 0046_meta_catalog_crud
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0047_refresh_comments_0046"
down_revision = "0046_meta_catalog_crud"
branch_labels = None
depends_on = None


def _execute(statement: str) -> None:
    if op.get_context().as_sql:
        op.execute(sa.text(statement))
        return
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    for statement in comment_statements(op.get_context().dialect.name):
        _execute(statement)


def downgrade() -> None:
    for statement in drop_comment_statements(op.get_context().dialect.name):
        _execute(statement)
```

- [ ] **Step 7: 执行注释迁移并验证**

```bash
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
alembic upgrade head
python -c "
import psycopg2
conn = psycopg2.connect('host=localhost port=5432 user=ai-user password=admin123 dbname=s2s_db')
cur = conn.cursor()
cur.execute(\"SELECT attname, col_description(attrelid, attnum) FROM pg_attribute WHERE attrelid='meta_catalog_entry'::regclass AND attname IN ('is_deleted','deleted_at','updated_at') ORDER BY attname\")
for r in cur.fetchall(): print(r)
conn.close()
"
```

Expected: 三列都有中文注释，无 NULL

- [ ] **Step 8: 提交**

```bash
git add console/backend/app/models/meta_catalog.py console/backend/app/models/__init__.py console/backend/app/models/comments.py console/backend/alembic/versions/0047_refresh_comments_0046.py console/backend/tests/unit/test_meta_catalog_models.py
git commit -m "feat(models): 新增 meta_catalog 两表 ORM 模型与软删列注释"
```

---

## Task 3: `_schema.py` 懒加载 + TTL + 两级回退

**这是全计划风险最高的任务**：`_schema.py` 是 `ConfigStore` 的地基，改坏了会带崩整个配置面。

**Files:**
- Modify: `console/backend/app/config/_schema.py`
- Modify: `console/backend/app/config/_store.py`（`ITEMS` → `items()`）
- Modify: `console/backend/app/services/cfg_config_service.py`（同上）
- Modify: `console/backend/scripts/validate_catalog_schema.py`（同上）
- Test: `console/backend/tests/unit/test_schema_lazy.py`

**契约变化：** 模块级常量 `ITEMS` / `CATALOG_OK` 改为函数 `items()` / `catalog_ok()`。`item_by_key()` / `item_for()` / `items_for_section()` / `coerce()` / `render()` / `ConfigItem` **签名与语义完全不变**。

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_schema_lazy.py`：

```python
from __future__ import annotations

import time

import pytest

from app.config import _schema


@pytest.fixture(autouse=True)
def _reset_cache():
    _schema.invalidate()
    yield
    _schema.invalidate()


def _console_row(stage="console", name="lb_mode", env="LB_MODE"):
    from app.models.meta_catalog import MetaCatalogConsoleEntry

    return MetaCatalogConsoleEntry(
        stage=stage,
        name=name,
        env_name=env,
        param_type="string",
        choices_json=[],
        source_priority=["db", "env", "default"],
        effect="hot",
        exposure="basic",
    )


def test_db_rows_win_over_file(monkeypatch, db_session):
    db_session.add(_console_row(name="lb_mode", env="LB_MODE"))
    db_session.commit()
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))

    keys = {item.key for item in _schema.items()}
    assert "console.lb_mode" in keys
    assert _schema.catalog_source() == "db"


def test_empty_table_falls_back_to_file(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: _schema.Path("docs/scene/parameter-catalog.yaml"))

    items = _schema.items()
    assert _schema.catalog_source() == "file"
    assert len(items) > 0


def test_db_error_falls_back_to_file(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(_schema, "catalog_path", lambda: _schema.Path("docs/scene/parameter-catalog.yaml"))

    assert _schema.catalog_source() == "file"
    assert _schema.catalog_ok() is True


def test_db_and_file_both_unavailable(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)

    assert _schema.items() == ()
    assert _schema.catalog_ok() is False
    assert _schema.catalog_source() == "none"
    assert _schema.item_by_key("console.lb_mode") is None


def test_ttl_expiry_reloads(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)
    monkeypatch.setattr(_schema, "_TTL_S", 0.05)

    assert _schema.items() == ()
    db_session.add(_console_row())
    db_session.commit()

    time.sleep(0.1)
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_invalidate_reloads_immediately(monkeypatch, db_session):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)

    assert _schema.items() == ()
    db_session.add(_console_row())
    db_session.commit()

    _schema.invalidate()
    assert {item.key for item in _schema.items()} == {"console.lb_mode"}


def test_item_by_key_contract_unchanged(monkeypatch, db_session):
    db_session.add(_console_row())
    db_session.commit()
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))

    item = _schema.item_by_key("console.lb_mode")
    assert item is not None
    assert item.section == "console"
    assert item.attr == "lb_mode"
    assert item.env == "LB_MODE"
    assert item.value_type == "str"
    assert item.hot is True
    assert _schema.item_for("console", "lb_mode") is item
    assert [i.key for i in _schema.items_for_section("console")] == ["console.lb_mode"]
    assert _schema.coerce(item, "round_robin") == "round_robin"
    assert _schema.render(item, "x") == "x"


def test_file_default_reads_yaml(monkeypatch):
    monkeypatch.setattr(_schema, "catalog_path", lambda: _schema.Path("docs/scene/parameter-catalog.yaml"))
    _schema.invalidate()
    assert _schema.file_default("console.lb_mode") is not None
    assert _schema.file_default("console.does_not_exist") is None
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_schema_lazy.py -v
```

Expected: FAIL — `AttributeError: module 'app.config._schema' has no attribute 'invalidate'`

- [ ] **Step 3: 改造 `_schema.py`**

替换 `console/backend/app/config/_schema.py` 第 151-183 行（从 `CATALOG_PATH = catalog_path()` 到文件末尾）为以下内容。**第 1-149 行（`ConfigItem`、`catalog_path()`、`_number()`、`_item_from_entry()`、`_entries()`、`_load_items()`、`coerce()`、`render()`）保持不动。**

```python
# ── 懒加载 + TTL 缓存（设计 2026-12-07 §3.2）──────────────────────────────
# 原先 ITEMS 是模块级常量、导入时一次性从 YAML 派生；DB 成为真源且前端可改之后，
# 运行中的控制台必须能感知变更，所以改成懒加载 + TTL + 写后失效。
_TTL_S = 2.0

_lock = threading.Lock()
_cached_items: tuple[ConfigItem, ...] | None = None
_cached_by_key: dict[str, ConfigItem] = {}
_cached_by_section_attr: dict[tuple[str, str], ConfigItem] = {}
_cached_source: str = "none"
_cached_until = 0.0
# YAML 里的 default，供值链路第二级使用（与元数据表的 default_value 无关）。
_cached_file_defaults: dict[str, str] = {}


def _default_session_factory():
    # 延迟导入：app.db.database 依赖 app.config.database，模块级导入会成环。
    from app.db.database import SessionLocal

    return SessionLocal


def _item_from_row(row) -> ConfigItem:
    """把一条 meta_catalog_console_entry 行翻译成登记项。"""
    return ConfigItem(
        section=row.stage,
        attr=row.name,
        env=row.env_name,
        value_type=TYPE_BY_CATALOG_TYPE.get(row.param_type, STR),
        description=row.what or "",
        choices=tuple(str(choice) for choice in (row.choices_json or ())),
        minimum=row.minimum,
        maximum=row.maximum,
        restart_required=row.effect == EFFECT_STARTUP,
    )


def _load_items_from_db() -> tuple[ConfigItem, ...]:
    """从 meta_catalog_console_entry 读全部未删除条目；表空或读库失败返回 ()。"""
    factory = _default_session_factory()
    from app.models.meta_catalog import MetaCatalogConsoleEntry
    from sqlalchemy import select

    with factory() as session:
        rows = session.scalars(
            select(MetaCatalogConsoleEntry)
            .where(MetaCatalogConsoleEntry.is_deleted.is_(False))
            .order_by(MetaCatalogConsoleEntry.stage, MetaCatalogConsoleEntry.name)
        ).all()
    if not rows:
        return ()
    items: list[ConfigItem] = []
    for row in rows:
        try:
            items.append(_item_from_row(row))
        except ValueError as exc:
            logger.error(f"元数据表条目无法登记，已跳过：{exc}")
    return tuple(items)


def _load_file_defaults(path: Path) -> dict[str, str]:
    """YAML 里 console_parameters[].default 的字符串形态（值链路第二级）。"""
    out: dict[str, str] = {}
    try:
        entries = _entries(path)
    except (OSError, ValueError) as exc:
        logger.warning(f"读取参数目录 default 失败：{exc}")
        return out
    for entry in entries:
        stage = str(entry.get("stage") or "").strip()
        name = str(entry.get("name") or "").strip()
        if not stage or not name:
            continue
        default = entry.get("default")
        if default is None:
            continue
        if isinstance(default, bool):
            out[f"{stage}.{name}"] = "true" if default else "false"
        elif isinstance(default, (list, dict)):
            import json

            out[f"{stage}.{name}"] = json.dumps(default, ensure_ascii=False)
        else:
            out[f"{stage}.{name}"] = str(default)
    return out


def _rebuild(items: tuple[ConfigItem, ...], source: str) -> None:
    global _cached_items, _cached_by_key, _cached_by_section_attr, _cached_source
    _cached_items = items
    _cached_by_key = {item.key: item for item in items}
    _cached_by_section_attr = {(item.section, item.attr): item for item in items}
    _cached_source = source


def _load() -> None:
    """填充缓存：DB 优先（整表），表空或失败回退 YAML（整表）。"""
    path = catalog_path()
    if path is not None:
        _cached_file_defaults.clear()
        _cached_file_defaults.update(_load_file_defaults(path))

    try:
        items = _load_items_from_db()
    except Exception as exc:  # 读库失败不是故障：降级到文件
        logger.warning(f"读取元数据表失败，本次回退参数目录文件：{exc}")
        items = ()

    if items:
        _rebuild(items, "db")
        return

    if path is None:
        _rebuild((), "none")
        logger.warning("参数目录与元数据表都不可用：配置登记表为空，所有开关退回环境变量默认值")
        return

    try:
        file_items = _load_items(path)
    except (OSError, yaml.YAMLError, ValueError) as exc:
        _rebuild((), "none")
        logger.error(f"参数目录 {path} 解析失败，配置登记表为空：{exc}")
        return
    _rebuild(file_items, "file" if file_items else "none")


def _ensure() -> None:
    now = time.monotonic()
    with _lock:
        if _cached_items is not None and now < _cached_until:
            return
        _load()
        global _cached_until
        _cached_until = time.monotonic() + _TTL_S


def items() -> tuple[ConfigItem, ...]:
    """全部登记项（DB 优先，回退 YAML）。替代原模块级常量 ITEMS。"""
    _ensure()
    with _lock:
        return _cached_items or ()


def catalog_ok() -> bool:
    """登记表是否可用。替代原模块级常量 CATALOG_OK。"""
    return bool(items())


def catalog_source() -> str:
    """当前元数据来源：'db' / 'file' / 'none'。"""
    _ensure()
    with _lock:
        return _cached_source


def file_default(key: str) -> str | None:
    """YAML 里的 default（值链路第二级）；文件无此键返回 None。"""
    _ensure()
    with _lock:
        return _cached_file_defaults.get(key)


def invalidate() -> None:
    """写端点调用后立即失效本进程缓存。"""
    global _cached_items, _cached_until
    with _lock:
        _cached_items = None
        _cached_until = 0.0


def item_by_key(key: str) -> ConfigItem | None:
    """按 `section.attr` 取登记项；未登记返回 None（不允许进表）。"""
    _ensure()
    with _lock:
        return _cached_by_key.get(key)


def item_for(section: str, attr: str) -> ConfigItem | None:
    """按分区与属性名取登记项。"""
    _ensure()
    with _lock:
        return _cached_by_section_attr.get((section, attr))


def items_for_section(section: str) -> list[ConfigItem]:
    return [item for item in items() if item.section == section]
```

同时在文件顶部 import 区追加：

```python
import threading
import time
```

**注意**：`coerce()` 与 `render()`（原第 193-229 行）必须保留在文件中，位置在 `items_for_section()` 之后。

- [ ] **Step 4: 更新三个调用点**

`console/backend/app/config/_store.py`：

```python
# 改 import
from app.config._schema import coerce, item_by_key, items, render
```

`get_raw()` 与 `snapshot()` / `seed_missing()` 里的 `ITEMS` 改为 `items()`：

```python
    def get_raw(self, key: str) -> tuple[str, str]:
        """返回 (值, 来源)；来源是 db / file / env。"""
        rows = self._rows()
        if key in rows:
            return rows[key], SOURCE_DB
        file_value = file_default(key)
        if file_value is not None:
            return file_value, SOURCE_FILE
        return self.env_value(key), SOURCE_ENV
```

（`file_default` 加进 import；`SOURCE_FILE = "file"` 常量在 `SOURCE_ENV` 旁新增。`snapshot()` 与 `seed_missing()` 里的 `for item in ITEMS` 改为 `for item in items()`。）

`console/backend/app/services/cfg_config_service.py`：

```python
from app.config._schema import coerce, item_by_key, items, render
```

`schema()` 里的 `for item in ITEMS` 改为 `for item in items()`。

`console/backend/scripts/validate_catalog_schema.py`：`_schema.ITEMS` 改为 `_schema.items()`，`_schema.CATALOG_OK` 改为 `_schema.catalog_ok()`。

- [ ] **Step 5: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_schema_lazy.py -v
```

Expected: 8 passed

- [ ] **Step 6: 回归现有配置面测试**

```bash
cd console/backend
python -m pytest tests/ -k "config or catalog or schema" -v
python scripts/validate_catalog_schema.py
```

Expected: 全绿；validate 输出「参数目录与配置项登记表一致：58 个配置项（58 条目录条目）」

- [ ] **Step 7: 提交**

```bash
git add console/backend/app/config/_schema.py console/backend/app/config/_store.py console/backend/app/services/cfg_config_service.py console/backend/scripts/validate_catalog_schema.py console/backend/tests/unit/test_schema_lazy.py
git commit -m "refactor(config): _schema 改懒加载+TTL，元数据 DB 优先回退 YAML"
```

---

## Task 4: `catalog_service.load()` DB 优先

**Files:**
- Modify: `console/backend/app/services/catalog_service.py`
- Test: `console/backend/tests/unit/test_catalog_service_db.py`

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_catalog_service_db.py`：

```python
from __future__ import annotations

import pytest

from app.models.meta_catalog import MetaCatalogEntry
from app.services import catalog_service


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    catalog_service.invalidate()
    yield
    catalog_service.invalidate()


def _row(stage, name, backend=None, default=None):
    return MetaCatalogEntry(
        stage=stage,
        backend=backend,
        name=name,
        param_type="string",
        default_value=default,
        choices_json=[],
        source_priority=["yaml", "env", "default"],
        effect="startup",
        exposure="basic",
    )


def test_db_rows_win(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3", default="Qwen/Qwen3.5-4B"))
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert loaded.available is True
    assert loaded.path == "db"
    assert [e.key for e in loaded.entries] == ["llm.model_name"]


def test_variant_keys_from_db(monkeypatch, db_session):
    db_session.add(_row("llm", "model_name", backend="qwen3"))
    db_session.add(_row("llm", "model_name", backend="responses-api"))
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert loaded.variant_keys == ["llm.model_name"]
    assert len(loaded.entries_for("llm.model_name")) == 2


def test_soft_deleted_rows_excluded(monkeypatch, db_session):
    live = _row("tts", "sample_rate", backend="voxcpm2")
    dead = _row("tts", "chunk_size", backend="voxcpm2")
    dead.is_deleted = True
    db_session.add_all([live, dead])
    db_session.commit()
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))

    loaded = catalog_service.load()
    assert [e.key for e in loaded.entries] == ["tts.sample_rate"]


def test_empty_table_falls_back_to_file(monkeypatch, db_session, tmp_path):
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    loaded = catalog_service.load()
    assert loaded.available is False


def test_db_error_falls_back_to_file(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: boom)
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    loaded = catalog_service.load()
    assert loaded.available is False
    assert "db down" not in loaded.hint  # 不把内部异常泄漏给调用方


def test_invalidate_reloads(monkeypatch, db_session):
    monkeypatch.setattr(catalog_service, "_default_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(catalog_service, "default_path", lambda: None)

    assert catalog_service.load().available is False
    db_session.add(_row("vad", "min_silence_ms"))
    db_session.commit()
    catalog_service.invalidate()
    assert [e.key for e in catalog_service.load().entries] == ["vad.min_silence_ms"]
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_catalog_service_db.py -v
```

Expected: FAIL — `AttributeError: module 'app.services.catalog_service' has no attribute 'invalidate'`

- [ ] **Step 3: 改造 `catalog_service.py`**

在 import 区追加：

```python
import threading
import time
```

替换第 139-176 行（`_cache` 定义到 `default_path()` 结束）为：

```python
# 解析 88 KB 的 YAML 每次刷新都浪费，文件只在有人编辑时变；DB 侧用
# (count, max(updated_at)) 做版本。两者都缓存，invalidate() 立即失效。
_TTL_S = 2.0
_lock = threading.Lock()
_cache: tuple[str, tuple[int, str], Catalog] | None = None
_cached_until = 0.0


def _default_session_factory():
    from app.db.database import SessionLocal

    return SessionLocal


def invalidate() -> None:
    """写端点调用后立即失效本进程缓存。"""
    global _cache, _cached_until
    with _lock:
        _cache = None
        _cached_until = 0.0


def _db_version(session) -> tuple[int, str]:
    from sqlalchemy import func, select

    from app.models.meta_catalog import MetaCatalogEntry

    row = session.execute(
        select(func.count(), func.coalesce(func.max(MetaCatalogEntry.updated_at), ""))
        .select_from(MetaCatalogEntry)
        .where(MetaCatalogEntry.is_deleted.is_(False))
    ).one()
    return int(row[0]), str(row[1])


def _entry_from_row(row, position: int) -> Entry:
    return Entry(
        stage=row.stage,
        backend=row.backend,
        name=row.name,
        type=row.param_type,
        default=row.default_value,
        choices=tuple(row.choices_json or ()),
        required=bool(row.is_required),
        effect=row.effect or "",
        exposure=row.exposure,
        impact=row.impact or "",
        change_cost=row.change_cost or "",
        risk=row.risk or "",
        source_ref=row.source_ref or "",
        source_priority=tuple(row.source_priority or ()),
        what=row.what or "",
        scope=row.scope or "",
        product_baseline=row.product_baseline,
        anchor=row.anchor or "",
    )


def _load_from_db() -> Catalog | None:
    """从 meta_catalog_entry 读全部未删除条目；表空或读库失败返回 None。"""
    from sqlalchemy import select

    from app.models.meta_catalog import MetaCatalogEntry

    factory = _default_session_factory()
    with factory() as session:
        rows = session.scalars(
            select(MetaCatalogEntry)
            .where(MetaCatalogEntry.is_deleted.is_(False))
            .order_by(MetaCatalogEntry.id)
        ).all()
        if not rows:
            return None
        entries: list[Entry] = []
        variants: list[str] = []
        seen: set[str] = set()
        for position, row in enumerate(rows):
            entry = _entry_from_row(row, position)
            if entry.key in seen and entry.key not in variants:
                variants.append(entry.key)
            seen.add(entry.key)
            entries.append(entry)
        return Catalog(
            available=True,
            path="db",
            schema=EXPECTED_SCHEMA,
            generated_from=str(rows[0].generated_from or ""),
            generated_at=str(rows[0].generated_at or ""),
            entries=entries,
            variant_keys=variants,
        )


def load(path: Path | None = None) -> Catalog:
    """DB 优先（整表），表空或读库失败回退文件。"""
    global _cache, _cached_until

    now = time.monotonic()
    with _lock:
        if _cache is not None and now < _cached_until:
            return _cache[2]

    try:
        version = _db_version(_default_session_factory()())
        loaded = _load_from_db()
        source = "db"
    except Exception as exc:  # 读库失败不是故障：降级到文件
        logger.warning("读取元数据表失败，本次回退参数目录文件：{}", exc)
        version = (0, "")
        loaded = None
        source = "file"

    if loaded is None:
        target = path or default_path()
        if target is None:
            loaded = Catalog(
                available=False,
                hint="no parameter-catalog.yaml found; set PARAM_CATALOG_PATH",
            )
            source = "none"
        else:
            try:
                mtime = target.stat().st_mtime
            except OSError as exc:
                loaded = Catalog(available=False, hint=f"cannot stat {target}: {exc}")
                source = "none"
            else:
                try:
                    loaded = _read(target)
                except CatalogError as exc:
                    logger.warning("catalog {} rejected: {}", target, exc)
                    loaded = Catalog(available=False, path=str(target), hint=str(exc))
                version = (0, str(mtime))

    with _lock:
        _cache = (source, version, loaded)
        _cached_until = time.monotonic() + _TTL_S
    return loaded
```

保留原有的 `default_path()`（第 169-176 行）与 `_read()` / `_entry()` 函数不动。

- [ ] **Step 4: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_catalog_service_db.py -v
```

Expected: 6 passed

- [ ] **Step 5: 回归 catalog API 测试**

```bash
cd console/backend
python -m pytest tests/integration/test_catalog_api.py -v
```

Expected: 全绿（该测试用 `catalog_client` fixture 改配置路径，DB 表空时仍走文件回退）

- [ ] **Step 6: 提交**

```bash
git add console/backend/app/services/catalog_service.py console/backend/tests/unit/test_catalog_service_db.py
git commit -m "refactor(catalog): load() DB 优先，缓存键扩为 (source, version)"
```

---

## Task 5: `ConfigStore` 完整三级链路

Task 3 Step 4 已把 `get_raw()` 改成三级；本任务补齐 `get()` 的两级 coerce、`snapshot()` 的三值 source、`source_summary()` 的四值。

**Files:**
- Modify: `console/backend/app/config/_store.py`
- Test: `console/backend/tests/unit/test_config_tiers.py`

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_config_tiers.py`：

```python
from __future__ import annotations

import pytest

from app.config import _schema
from app.config._store import SOURCE_DB, SOURCE_ENV, SOURCE_FILE, ConfigStore


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    _schema.invalidate()
    monkeypatch.setattr(_schema, "catalog_path", lambda: None)
    yield
    _schema.invalidate()


def _store(defaults, session):
    return ConfigStore(defaults, session_factory=lambda: session)


def _add_console_row(db_session, name="lb_mode", env="LB_MODE", choices=None):
    from app.models.meta_catalog import MetaCatalogConsoleEntry

    db_session.add(
        MetaCatalogConsoleEntry(
            stage="console",
            name=name,
            env_name=env,
            param_type="string",
            choices_json=choices or [],
            source_priority=["db", "env", "default"],
            effect="hot",
            exposure="basic",
        )
    )
    db_session.commit()


def test_all_three_tiers_absent_uses_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("env_default", SOURCE_ENV)


def test_file_tier_beats_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: "file_default")
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("file_default", SOURCE_FILE)


def test_db_tier_beats_file(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: "file_default")
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "env_default"}}, db_session)

    value, source = store.get_raw("console.lb_mode")
    assert (value, source) == ("db_value", SOURCE_DB)


def test_invalid_db_value_falls_to_file(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, choices=["round_robin", "least_conn"])
    monkeypatch.setattr(_schema, "file_default", lambda key: "round_robin")
    db_session.add(CfgConfig(config_key="console.lb_mode", value="not_in_choices"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "least_conn"}}, db_session)

    assert store.get("console.lb_mode") == "round_robin"
    assert store.source("console.lb_mode") == SOURCE_DB


def test_invalid_file_value_falls_to_env(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, choices=["round_robin"])
    monkeypatch.setattr(_schema, "file_default", lambda key: "bogus")
    store = _store({"console": {"lb_mode": "round_robin"}}, db_session)

    assert store.get("console.lb_mode") == "round_robin"


def test_snapshot_reports_three_sources(db_session, monkeypatch):
    from app.models.cfg_config import CfgConfig

    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session, name="lb_mode")
    _add_console_row(db_session, name="lb_upstream_timeout_s", env="LB_TIMEOUT")
    monkeypatch.setattr(
        _schema,
        "file_default",
        lambda key: "file_default" if key == "console.lb_upstream_timeout_s" else None,
    )
    db_session.add(CfgConfig(config_key="console.lb_mode", value="db_value"))
    db_session.commit()
    store = _store({"console": {"lb_mode": "e", "lb_upstream_timeout_s": "e2"}}, db_session)

    sources = {row["key"]: row["source"] for row in store.snapshot()}
    assert sources["console.lb_mode"] == SOURCE_DB
    assert sources["console.lb_upstream_timeout_s"] == SOURCE_FILE


def test_source_summary_values(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    _add_console_row(db_session)
    monkeypatch.setattr(_schema, "file_default", lambda key: None)
    store = _store({"console": {"lb_mode": "e"}}, db_session)
    assert store.source_summary() == SOURCE_ENV

    monkeypatch.setattr(_schema, "file_default", lambda key: "f")
    store.invalidate()
    assert store.source_summary() == SOURCE_FILE

    from app.models.cfg_config import CfgConfig

    db_session.add(CfgConfig(config_key="console.lb_mode", value="d"))
    db_session.commit()
    store.invalidate()
    assert store.source_summary() == SOURCE_DB


def test_unregistered_key_raises(db_session, monkeypatch):
    monkeypatch.setattr(_schema, "_default_session_factory", lambda: (lambda: db_session))
    store = _store({}, db_session)
    with pytest.raises(KeyError):
        store.get("console.nope")
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_config_tiers.py -v
```

Expected: FAIL — `ImportError: cannot import name 'SOURCE_FILE'`

- [ ] **Step 3: 补齐 `_store.py`**

在常量区追加：

```python
SOURCE_DB = "db"
SOURCE_FILE = "file"
SOURCE_ENV = "env"
```

`get()` 改为两级 coerce + 逐级降级：

```python
    def get(self, key: str):
        """按登记类型返回有效值：db → file → env，逐级 coerce，非法则降级。"""
        item = item_by_key(key)
        if item is None:
            raise KeyError(key)
        raw, source = self.get_raw(key)
        if source in (SOURCE_DB, SOURCE_FILE):
            try:
                return coerce(item, raw)
            except ValueError:
                logger.warning(f"配置 {key} 的 {source} 值 {raw!r} 不合法，降级到下一级")
        return self._defaults.get(item.section, {}).get(item.attr)
```

`source_summary()` 改为四值：

```python
    def source_summary(self) -> str:
        """来源概览：db / file / env / mixed。"""
        rows = self._rows()
        total = len(items())
        if not total:
            return SOURCE_ENV
        db_count = len(rows)
        file_count = sum(
            1
            for item in items()
            if item.key not in rows and file_default(item.key) is not None
        )
        if db_count >= total:
            return SOURCE_DB
        if db_count == 0 and file_count == 0:
            return SOURCE_ENV
        if db_count == 0 and file_count >= total:
            return SOURCE_FILE
        return "mixed"
```

import 区确认包含：

```python
from app.config._schema import coerce, file_default, item_by_key, items, render
```

- [ ] **Step 4: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_config_tiers.py -v
```

Expected: 8 passed

- [ ] **Step 5: 回归**

```bash
cd console/backend
python -m pytest tests/ -k "config or catalog or schema" -v
python scripts/validate_catalog_schema.py
```

Expected: 全绿

- [ ] **Step 6: 提交**

```bash
git add console/backend/app/config/_store.py console/backend/tests/unit/test_config_tiers.py
git commit -m "feat(config): ConfigStore 值链路扩为 db→file→env 三级"
```

---

## Task 6: Repository 与 Schemas

**Files:**
- Create: `console/backend/app/repositories/meta_catalog_repository.py`
- Create: `console/backend/app/schemas/meta_catalog.py`
- Test: `console/backend/tests/unit/test_meta_catalog_repository.py`

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_meta_catalog_repository.py`：

```python
from __future__ import annotations

from datetime import datetime, timezone

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry
from app.repositories.meta_catalog_repository import MetaCatalogRepository

MODEL_BY_SOURCE = {
    "parameters": MetaCatalogEntry,
    "console": MetaCatalogConsoleEntry,
}


def _seed(db_session, source="parameters", **kw):
    model = MODEL_BY_SOURCE[source]
    base = dict(stage="llm", name="model_name", param_type="string", effect="hot", exposure="basic")
    if source == "console":
        base.update(env_name="LB_MODE", stage="console", name="lb_mode")
    base.update(kw)
    row = model(**base)
    db_session.add(row)
    db_session.commit()
    return row


def test_list_excludes_soft_deleted(db_session):
    live = _seed(db_session, name="a")
    dead = _seed(db_session, name="b")
    dead.is_deleted = True
    db_session.commit()

    repo = MetaCatalogRepository(db_session, "parameters")
    assert [r.id for r in repo.list()] == [live.id]
    assert {r.id for r in repo.list(include_deleted=True)} == {live.id, dead.id}


def test_filter_by_stage_backend_exposure(db_session):
    _seed(db_session, stage="llm", name="a", backend="qwen3", exposure="basic")
    _seed(db_session, stage="tts", name="b", backend="voxcpm2", exposure="expert")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert len(repo.list(stage="llm")) == 1
    assert len(repo.list(backend="voxcpm2")) == 1
    assert len(repo.list(exposure="basic")) == 1


def test_search_matches_name_what_source_ref(db_session):
    _seed(db_session, name="model_name", what="模型名", source_ref="api/llm.py:LLMConfig.model")
    _seed(db_session, name="other", what="无关", source_ref="api/tts.py:TTSConfig.rate")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert len(repo.list(q="model")) == 1
    assert len(repo.list(q="模型")) == 1
    assert len(repo.list(q="tts.py")) == 1
    assert len(repo.list(q="不存在")) == 0


def test_count_matches_list_filters(db_session):
    for i in range(5):
        _seed(db_session, name=f"p{i}")
    repo = MetaCatalogRepository(db_session, "parameters")
    assert repo.count() == 5
    assert repo.count(stage="llm") == 5
    assert repo.count(stage="tts") == 0


def test_find_conflict_ignores_self_and_deleted(db_session):
    row = _seed(db_session, stage="llm", name="model_name", backend="qwen3")
    repo = MetaCatalogRepository(db_session, "parameters")

    assert repo.find_conflict(stage="llm", backend="qwen3", name="model_name") is None
    assert repo.find_conflict(stage="llm", backend="qwen3", name="model_name", exclude_id=row.id) is None

    other = repo.find_conflict(stage="llm", backend="responses-api", name="model_name")
    assert other is None  # backend 不同不冲突


def test_find_conflict_detects_soft_deleted(db_session):
    row = _seed(db_session, stage="llm", name="model_name", backend="qwen3")
    row.is_deleted = True
    db_session.commit()
    repo = MetaCatalogRepository(db_session, "parameters")

    conflict = repo.find_conflict(stage="llm", backend="qwen3", name="model_name")
    assert conflict is not None
    assert conflict.is_deleted is True


def test_soft_delete_and_restore(db_session):
    row = _seed(db_session)
    repo = MetaCatalogRepository(db_session, "parameters")

    repo.soft_delete(row)
    assert row.is_deleted is True
    assert isinstance(row.deleted_at, datetime)

    repo.restore(row)
    assert row.is_deleted is False
    assert row.deleted_at is None


def test_console_source_uses_console_model(db_session):
    row = _seed(db_session, source="console")
    repo = MetaCatalogRepository(db_session, "console")
    assert repo.model is MetaCatalogConsoleEntry
    assert repo.get(row.id) is not None
    assert repo.find_conflict(stage="console", backend=None, name="lb_mode") is None
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_repository.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.repositories.meta_catalog_repository'`

- [ ] **Step 3: 写 Repository**

创建 `console/backend/app/repositories/meta_catalog_repository.py`：

```python
"""参数目录元数据读写（设计 2026-12-07 §3.4）。

两段字段不同（parameters 有 backend，console 有 env_name/minimum/maximum），
所以按 `source` 参数选模型，不做多态基类——两张表的列集合本就不该被强行对齐。

软删语义：默认查询排除 `is_deleted = TRUE`；唯一性冲突检测要**包含**软删行，
因为部分唯一索引（`WHERE is_deleted = FALSE`）允许软删行与活跃行同名，
服务层需要据此给出「已存在同名的已删除条目，可恢复」的 409。
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.meta_catalog import MetaCatalogConsoleEntry, MetaCatalogEntry

MODEL_BY_SOURCE = {
    "parameters": MetaCatalogEntry,
    "console": MetaCatalogConsoleEntry,
}


class MetaCatalogRepository:
    def __init__(self, session: Session, source: str) -> None:
        if source not in MODEL_BY_SOURCE:
            raise ValueError(f"unknown source {source!r}, expected one of {sorted(MODEL_BY_SOURCE)}")
        self.session = session
        self.source = source
        self.model = MODEL_BY_SOURCE[source]

    def _filters(self, *, stage, backend, exposure, q, include_deleted):
        clauses = []
        if not include_deleted:
            clauses.append(self.model.is_deleted.is_(False))
        if stage:
            clauses.append(self.model.stage == stage)
        if backend and self.source == "parameters":
            clauses.append(self.model.backend == backend)
        if exposure:
            clauses.append(self.model.exposure == exposure)
        if q:
            like = f"%{q}%"
            clauses.append(
                or_(
                    self.model.name.ilike(like),
                    self.model.what.ilike(like),
                    self.model.source_ref.ilike(like),
                )
            )
        return clauses

    def list(
        self,
        *,
        stage: str | None = None,
        backend: str | None = None,
        exposure: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        offset: int = 0,
        limit: int | None = None,
    ):
        stmt = select(self.model).where(
            *self._filters(
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
            )
        )
        order = [self.model.stage, self.model.name]
        if self.source == "parameters":
            order.insert(1, self.model.backend)
        stmt = stmt.order_by(*order).offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)
        return list(self.session.scalars(stmt).all())

    def count(
        self,
        *,
        stage: str | None = None,
        backend: str | None = None,
        exposure: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
    ) -> int:
        stmt = select(func.count()).select_from(self.model).where(
            *self._filters(
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
            )
        )
        return int(self.session.scalar(stmt) or 0)

    def get(self, row_id: int):
        return self.session.get(self.model, row_id)

    def find_conflict(
        self,
        *,
        stage: str,
        backend: str | None,
        name: str,
        exclude_id: int | None = None,
    ):
        """查同名条目（**含软删行**）；backend 仅 parameters 段参与比对。"""
        clauses = [self.model.stage == stage, self.model.name == name]
        if self.source == "parameters":
            clauses.append(
                self.model.backend.is_(None) if backend is None else self.model.backend == backend
            )
        if exclude_id is not None:
            clauses.append(self.model.id != exclude_id)
        return self.session.scalar(select(self.model).where(*clauses).limit(1))

    def add(self, row) -> None:
        self.session.add(row)
        self.session.commit()
        self.session.refresh(row)

    def commit(self, row) -> None:
        self.session.commit()
        self.session.refresh(row)

    def soft_delete(self, row) -> None:
        row.is_deleted = True
        row.deleted_at = datetime.now(timezone.utc)
        self.commit(row)

    def restore(self, row) -> None:
        row.is_deleted = False
        row.deleted_at = None
        self.commit(row)
```

- [ ] **Step 4: 写 Schemas**

创建 `console/backend/app/schemas/meta_catalog.py`：

```python
"""参数元数据 CRUD 的请求/响应模型（设计 2026-12-07 §3.4）。

两段字段不同，用两个请求模型分别承载；`source` 字段决定用哪个。
`catalog_version` / `generated_from` / `generated_at` 由后端维护，客户端不可提交。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EXPOSURES = ("basic", "advanced", "expert", "ops")
EFFECTS = ("startup", "hot", "both")
PARAM_TYPES = ("string", "integer", "float", "boolean", "array", "object", "fixed", "list")


class _EntryBase(BaseModel):
    stage: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    param_type: str = Field(min_length=1, max_length=16)
    default_value: str | None = None
    choices_json: list[Any] = Field(default_factory=list)
    is_required: bool = False
    source_priority: list[str] = Field(default_factory=list)
    effect: str = Field(min_length=1, max_length=16)
    exposure: str = Field(min_length=1, max_length=16)
    impact: str = Field(default="", max_length=32)
    change_cost: str = Field(default="", max_length=32)
    risk: str | None = None
    source_ref: str = Field(default="", max_length=255)
    what: str = Field(default="", max_length=255)

    @model_validator(mode="after")
    def _check_enums(self):
        if self.param_type not in PARAM_TYPES:
            raise ValueError(f"param_type 必须是 {', '.join(PARAM_TYPES)} 之一")
        if self.effect not in EFFECTS:
            raise ValueError(f"effect 必须是 {', '.join(EFFECTS)} 之一")
        if self.exposure not in EXPOSURES:
            raise ValueError(f"exposure 必须是 {', '.join(EXPOSURES)} 之一")
        return self


class ParametersEntryRequest(_EntryBase):
    """`parameters` 段条目：独有 backend / scope / anchor / product_baseline。"""

    backend: str | None = Field(default=None, max_length=64)
    scope: str = Field(default="", max_length=32)
    anchor: str = Field(default="", max_length=255)
    product_baseline: Any | None = None


class ConsoleEntryRequest(_EntryBase):
    """`console_parameters` 段条目：独有 env_name（必填）/ minimum / maximum。"""

    env_name: str = Field(min_length=1, max_length=64)
    minimum: float | None = None
    maximum: float | None = None

    @model_validator(mode="after")
    def _check_range(self):
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum 不得大于 maximum")
        return self


class MetaCatalogListQuery(BaseModel):
    source: Literal["parameters", "console"]
    stage: str | None = None
    backend: str | None = None
    exposure: str | None = None
    q: str | None = None
    include_deleted: bool = False
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)
```

- [ ] **Step 5: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_repository.py -v
```

Expected: 8 passed

- [ ] **Step 6: 提交**

```bash
git add console/backend/app/repositories/meta_catalog_repository.py console/backend/app/schemas/meta_catalog.py console/backend/tests/unit/test_meta_catalog_repository.py
git commit -m "feat(catalog): 新增 meta_catalog repository 与请求模型"
```

---

## Task 7: Service、Router 与权限

**Files:**
- Create: `console/backend/app/services/meta_catalog_service.py`
- Create: `console/backend/app/routers/meta_catalog.py`
- Modify: `console/backend/app/core/permissions.py`
- Modify: `console/backend/app/core/router_registry.py`
- Test: `console/backend/tests/unit/test_meta_catalog_service.py`

- [ ] **Step 1: 写失败的测试**

创建 `console/backend/tests/unit/test_meta_catalog_service.py`：

```python
from __future__ import annotations

import pytest

from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import meta_catalog_service
from app.services.meta_catalog_service import MetaCatalogError


def _params_payload(**kw):
    base = dict(
        stage="llm",
        name="model_name",
        backend="qwen3",
        param_type="string",
        effect="hot",
        exposure="basic",
    )
    base.update(kw)
    return ParametersEntryRequest(**base)


def _console_payload(**kw):
    base = dict(
        stage="console",
        name="lb_mode",
        env_name="LB_MODE",
        param_type="string",
        effect="hot",
        exposure="basic",
    )
    base.update(kw)
    return ConsoleEntryRequest(**base)


def test_create_parameters_entry(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert row.id is not None
    assert row.key == "llm.model_name"
    assert row.catalog_version == "s2s-parameter-catalog-v1"
    assert row.is_deleted is False


def test_create_rejects_duplicate(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert "已存在" in str(exc.value)


def test_create_conflict_with_soft_deleted_offers_restore(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.soft_delete(db_session, "parameters", row.id)
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert "可恢复" in str(exc.value)


def test_same_name_different_backend_allowed(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload(backend="qwen3"))
    row = meta_catalog_service.create(db_session, "parameters", _params_payload(backend="responses-api"))
    assert row.backend == "responses-api"


def test_update_entry(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    updated = meta_catalog_service.update(
        db_session, "parameters", row.id, _params_payload(what="改过了", exposure="expert")
    )
    assert updated.what == "改过了"
    assert updated.exposure == "expert"


def test_update_missing_raises(db_session):
    with pytest.raises(MetaCatalogError) as exc:
        meta_catalog_service.update(db_session, "parameters", 9999, _params_payload())
    assert "不存在" in str(exc.value)


def test_soft_delete_and_restore(db_session):
    row = meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.soft_delete(db_session, "parameters", row.id)
    assert meta_catalog_service.get(db_session, "parameters", row.id).is_deleted is True

    meta_catalog_service.restore(db_session, "parameters", row.id)
    assert meta_catalog_service.get(db_session, "parameters", row.id).is_deleted is False


def test_console_requires_env_name(db_session):
    with pytest.raises(ValueError):
        _console_payload(env_name="")


def test_list_pagination(db_session):
    for i in range(7):
        meta_catalog_service.create(db_session, "parameters", _params_payload(name=f"p{i}"))
    page = meta_catalog_service.list_page(db_session, "parameters", page=1, page_size=3)
    assert page["total"] == 7
    assert len(page["items"]) == 3
    assert page["page"] == 1
    assert page["pageSize"] == 3


def test_export_yaml_round_trip(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    text = meta_catalog_service.export_yaml(db_session, "parameters")
    assert "schema: s2s-parameter-catalog-v1" in text
    assert "model_name" in text
    assert "parameters:" in text


def test_export_yaml_both_sections(db_session):
    meta_catalog_service.create(db_session, "parameters", _params_payload())
    meta_catalog_service.create(db_session, "console", _console_payload())
    text = meta_catalog_service.export_yaml(db_session, None)
    assert "parameters:" in text
    assert "console_parameters:" in text


def test_write_invalidates_caches(db_session, monkeypatch):
    calls = []
    from app.config import _schema
    from app.services import catalog_service

    monkeypatch.setattr(_schema, "invalidate", lambda: calls.append("schema"))
    monkeypatch.setattr(catalog_service, "invalidate", lambda: calls.append("catalog"))

    meta_catalog_service.create(db_session, "parameters", _params_payload())
    assert calls == ["schema", "catalog"]
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_service.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.meta_catalog_service'`

- [ ] **Step 3: 写 Service**

创建 `console/backend/app/services/meta_catalog_service.py`：

```python
"""参数元数据业务层（设计 2026-12-07 §3.4）。

三条规矩：

1. **写后必须失效两级缓存**——`_schema`（console 段登记表）与 `catalog_service`
   （parameters 段目录）各自独立缓存，只失效一个会让运行中的控制台读到旧元数据。
2. **唯一性冲突要区分「活跃行」与「软删行」**——部分唯一索引允许同名软删行存在，
   冲突时提示「可恢复」而不是笼统报错。
3. **校验在 schema 层做**（Pydantic），这里只处理跨字段与跨行约束。
"""

from __future__ import annotations

from typing import Any

import yaml
from sqlalchemy.orm import Session

from app.config import _schema
from app.repositories.meta_catalog_repository import MetaCatalogRepository
from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import catalog_service

CATALOG_VERSION = "s2s-parameter-catalog-v1"

REQUEST_MODEL_BY_SOURCE = {
    "parameters": ParametersEntryRequest,
    "console": ConsoleEntryRequest,
}


class MetaCatalogError(ValueError):
    """元数据不合法：不存在、唯一性冲突等（调用方据此回 400/404/409）。"""


def _invalidate_caches() -> None:
    _schema.invalidate()
    catalog_service.invalidate()


def _repo(session: Session, source: str) -> MetaCatalogRepository:
    try:
        return MetaCatalogRepository(session, source)
    except ValueError as exc:
        raise MetaCatalogError(str(exc)) from exc


def _as_dict(payload) -> dict[str, Any]:
    return payload.model_dump(exclude_unset=False)


def list_page(
    session: Session,
    source: str,
    *,
    stage: str | None = None,
    backend: str | None = None,
    exposure: str | None = None,
    q: str | None = None,
    include_deleted: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    repo = _repo(session, source)
    filters = dict(
        stage=stage, backend=backend, exposure=exposure, q=q, include_deleted=include_deleted
    )
    total = repo.count(**filters)
    rows = repo.list(**filters, offset=(page - 1) * page_size, limit=page_size)
    return {
        "source": source,
        "items": [_row_to_json(row) for row in rows],
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


def get(session: Session, source: str, row_id: int):
    row = _repo(session, source).get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    return row


def create(session: Session, source: str, payload):
    repo = _repo(session, source)
    data = _as_dict(payload)
    backend = data.get("backend") if source == "parameters" else None
    conflict = repo.find_conflict(stage=data["stage"], backend=backend, name=data["name"])
    if conflict is not None:
        if conflict.is_deleted:
            raise MetaCatalogError(
                f"已存在同名的已删除条目（id={conflict.id}），可恢复后再编辑"
            )
        raise MetaCatalogError(f"已存在同名条目：{data['stage']}.{data['name']}")

    model = repo.model
    row = model(catalog_version=CATALOG_VERSION, **data)
    repo.add(row)
    _invalidate_caches()
    return row


def update(session: Session, source: str, row_id: int, payload):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")

    data = _as_dict(payload)
    backend = data.get("backend") if source == "parameters" else None
    conflict = repo.find_conflict(
        stage=data["stage"], backend=backend, name=data["name"], exclude_id=row_id
    )
    if conflict is not None:
        if conflict.is_deleted:
            raise MetaCatalogError(
                f"已存在同名的已删除条目（id={conflict.id}），可恢复后再编辑"
            )
        raise MetaCatalogError(f"已存在同名条目：{data['stage']}.{data['name']}")

    for field, value in data.items():
        setattr(row, field, value)
    repo.commit(row)
    _invalidate_caches()
    return row


def soft_delete(session: Session, source: str, row_id: int):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    repo.soft_delete(row)
    _invalidate_caches()
    return row


def restore(session: Session, source: str, row_id: int):
    repo = _repo(session, source)
    row = repo.get(row_id)
    if row is None:
        raise MetaCatalogError(f"{source} 段不存在 id={row_id} 的条目")
    if not row.is_deleted:
        raise MetaCatalogError(f"id={row_id} 未被删除，无需恢复")
    repo.restore(row)
    _invalidate_caches()
    return row


def _row_to_json(row) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column in row.__table__.columns:
        value = getattr(row, column.name)
        if hasattr(value, "isoformat"):
            value = value.isoformat()
        out[column.name] = value
    out["key"] = row.key
    return out


def _row_to_yaml_entry(row, source: str) -> dict[str, Any]:
    """把行转成 catalog YAML 的条目形态（snake_case，与原文件一致）。"""
    if source == "parameters":
        return {
            "stage": row.stage,
            "backend": row.backend,
            "name": row.name,
            "type": row.param_type,
            "default": row.default_value,
            "choices": list(row.choices_json or []),
            "required": bool(row.is_required),
            "source_priority": list(row.source_priority or []),
            "effect": row.effect,
            "exposure": row.exposure,
            "impact": row.impact,
            "change_cost": row.change_cost,
            "risk": row.risk,
            "source_ref": row.source_ref,
            "what": row.what,
            "scope": row.scope,
            "product_baseline": row.product_baseline,
            "anchor": row.anchor,
        }
    return {
        "stage": row.stage,
        "name": row.name,
        "env": row.env_name,
        "type": row.param_type,
        "default": row.default_value,
        "choices": list(row.choices_json or []),
        "minimum": row.minimum,
        "maximum": row.maximum,
        "required": bool(row.is_required),
        "source_priority": list(row.source_priority or []),
        "effect": row.effect,
        "exposure": row.exposure,
        "impact": row.impact,
        "change_cost": row.change_cost,
        "risk": row.risk,
        "source_ref": row.source_ref,
        "what": row.what,
    }


def export_yaml(session: Session, source: str | None) -> str:
    """导出为 catalog YAML 文本；source 为 None 时返回完整文档（两段都含）。"""
    document: dict[str, Any] = {"schema": CATALOG_VERSION}
    sources = ("parameters", "console") if source is None else (source,)
    for name in sources:
        rows = _repo(session, name).list(include_deleted=False)
        document[f"{name}_parameters" if name == "console" else "parameters"] = [
            _row_to_yaml_entry(row, name) for row in rows
        ]
    if "console_parameters" in document:
        # 保持原文件段名顺序：parameters 在前，console_parameters 在后。
        ordered = {"schema": document["schema"]}
        ordered["parameters"] = document.get("parameters", [])
        ordered["console_parameters"] = document["console_parameters"]
        document = ordered
    return yaml.safe_dump(document, allow_unicode=True, sort_keys=False, default_flow_style=False)
```

- [ ] **Step 4: 加权限码**

修改 `console/backend/app/core/permissions.py`——在 `PERMISSION_ROLES` 字典里 `"console:settings:query"` 附近追加：

```python
    # 参数元数据（设计 2026-12-07 §3.5）：查询 operator 可看，写仅管理员。
    "console:catalog:query": frozenset({"admin", "operator"}),
    "console:catalog:write": frozenset({"admin"}),
```

- [ ] **Step 5: 写 Router**

创建 `console/backend/app/routers/meta_catalog.py`：

```python
"""参数元数据 CRUD 接口（设计 2026-12-07 §3.4）。

读给所有登录用户（console:catalog:query），写仅管理员（console:catalog:write）。
写操作审计只记字段名不记值——沿用 `param_audit.fields` 的既有口径。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.schemas.common import ok
from app.schemas.meta_catalog import ConsoleEntryRequest, ParametersEntryRequest
from app.services import meta_catalog_service
from app.services.meta_catalog_service import MetaCatalogError

router = APIRouter(prefix="/api/v1/meta-catalog", tags=["meta-catalog"])

_REQUEST_MODEL = {"parameters": ParametersEntryRequest, "console": ConsoleEntryRequest}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def _payload(source: str, body: dict):
    model = _REQUEST_MODEL.get(source)
    if model is None:
        raise ApiError("invalid_parameter", f"unknown source {source!r}", 400)
    try:
        return model(**body)
    except Exception as exc:  # Pydantic 校验失败
        raise ApiError("invalid_request", str(exc), 400) from exc


@router.get("/entries")
def list_entries(
    db: DbSession,
    source: str = Query(...),
    stage: str | None = None,
    backend: str | None = None,
    exposure: str | None = None,
    q: str | None = None,
    include_deleted: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        return ok(
            meta_catalog_service.list_page(
                db,
                source,
                stage=stage,
                backend=backend,
                exposure=exposure,
                q=q,
                include_deleted=include_deleted,
                page=page,
                page_size=page_size,
            )
        )
    except MetaCatalogError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc


@router.get("/entries/{row_id}")
def get_entry(
    row_id: int,
    db: DbSession,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    try:
        row = meta_catalog_service.get(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("not_found", str(exc), 404) from exc
    return ok(meta_catalog_service._row_to_json(row))


@router.post("/entries")
def create_entry(
    body: dict,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    payload = _payload(source, body)
    try:
        row = meta_catalog_service.create(db, source, payload)
    except MetaCatalogError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.create",
        profile=source,
        fields=sorted(body.keys()),
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.put("/entries/{row_id}")
def update_entry(
    row_id: int,
    body: dict,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    payload = _payload(source, body)
    try:
        row = meta_catalog_service.update(db, source, row_id, payload)
    except MetaCatalogError as exc:
        status = 404 if "不存在" in str(exc) else 409
        raise ApiError("not_found" if status == 404 else "conflict", str(exc), status) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.update",
        profile=source,
        fields=sorted(body.keys()),
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.delete("/entries/{row_id}")
def delete_entry(
    row_id: int,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        meta_catalog_service.soft_delete(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("not_found", str(exc), 404) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.delete",
        profile=source,
        fields=["id"],
        request_id=_request_id(request),
    )
    return ok({"id": row_id, "is_deleted": True})


@router.post("/entries/{row_id}/restore")
def restore_entry(
    row_id: int,
    db: DbSession,
    request: Request,
    source: str = Query(...),
    user: CurrentUser = Depends(require_permission("console:catalog:write")),
):
    try:
        row = meta_catalog_service.restore(db, source, row_id)
    except MetaCatalogError as exc:
        raise ApiError("invalid_request", str(exc), 400) from exc
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="meta_catalog.restore",
        profile=source,
        fields=["id"],
        request_id=_request_id(request),
    )
    return ok(meta_catalog_service._row_to_json(row))


@router.get("/export", response_class=PlainTextResponse)
def export_yaml(
    db: DbSession,
    source: str | None = None,
    user: CurrentUser = Depends(require_permission("console:catalog:query")),
):
    """导出为 catalog YAML；source 省略时返回完整文档（两段都含）。"""
    try:
        text = meta_catalog_service.export_yaml(db, source)
    except MetaCatalogError as exc:
        raise ApiError("invalid_parameter", str(exc), 400) from exc
    return PlainTextResponse(text, media_type="application/x-yaml")
```

- [ ] **Step 6: 注册 router**

修改 `console/backend/app/core/router_registry.py`——在 `from app.routers import (...)` 的导入列表里 `catalog,` 之后加一行：

```python
        meta_catalog,
```

在 `app.include_router(catalog.router)` 之后加：

```python
    # 参数元数据 CRUD（设计 2026-12-07 §3.4）：读 operator 可看，写仅管理员。
    app.include_router(meta_catalog.router)
```

- [ ] **Step 7: 运行测试确认通过**

```bash
cd console/backend
python -m pytest tests/unit/test_meta_catalog_service.py -v
```

Expected: 11 passed

- [ ] **Step 8: 验证端点已注册**

```bash
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
python -c "
from app.main import create_app
app = create_app()
for r in app.routes:
    p = getattr(r, 'path', '')
    if 'meta-catalog' in p:
        print(sorted(getattr(r, 'methods', []) or []), p)
"
```

Expected: 列出 7 个端点路径

- [ ] **Step 9: 提交**

```bash
git add console/backend/app/services/meta_catalog_service.py console/backend/app/routers/meta_catalog.py console/backend/app/core/permissions.py console/backend/app/core/router_registry.py console/backend/tests/unit/test_meta_catalog_service.py
git commit -m "feat(catalog): 新增 meta_catalog CRUD 端点与 console:catalog:* 权限码"
```

---

## Task 8: 同步与校验脚本调整

**Files:**
- Modify: `console/backend/scripts/generate_catalog_seed_sql.py`
- Modify: `console/backend/scripts/validate_catalog_schema.py`

- [ ] **Step 1: 改播种脚本为「仅当表空时播种」**

修改 `console/backend/scripts/generate_catalog_seed_sql.py`——把 `TRUNCATE` + 全量 INSERT 的策略改成幂等播种。在生成 SQL 的头部注释与 `TRUNCATE` 语句处替换：

```sql
-- ============================================================
-- 参数目录元数据播种（PostgreSQL）
-- 设计 2026-12-07 §3.6：DB 是元数据真源，前端可 CRUD，所以这里不再 TRUNCATE 重灌——
-- 改为幂等插入：已存在的行跳过，不覆盖前端改动。
-- 需要整体重置时手工执行：TRUNCATE meta_catalog_entry, meta_catalog_console_entry RESTART IDENTITY;
-- ============================================================
```

并把每条 `INSERT INTO meta_catalog_entry (...) VALUES (...)` 末尾的 `;` 改为：

```sql
ON CONFLICT (stage, backend, name) WHERE is_deleted = FALSE DO NOTHING;
```

`meta_catalog_console_entry` 同理，冲突目标为 `(stage, name) WHERE is_deleted = FALSE`。

`cfg_config` 段保持现有的 `ON CONFLICT (config_key) DO UPDATE`（只更新元数据列、不碰 `value`）不变。

- [ ] **Step 2: 重新生成播种 SQL**

```bash
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
python scripts/generate_catalog_seed_sql.py --out ../docs/scene/parameter-catalog-seed.sql
```

Expected: 生成成功，文件里不再有 `TRUNCATE`，每条 INSERT 带 `ON CONFLICT ... DO NOTHING`

- [ ] **Step 3: 改校验脚本为 DB ↔ pydantic-settings**

修改 `console/backend/scripts/validate_catalog_schema.py` 的 `check_consistency()`——数据来源从 YAML 改为 `_schema.items()`（已由 Task 3 改成 DB 优先）：

```python
def check_consistency(items, errors: list[str]) -> None:
    """元数据（DB 优先，回退 YAML）与 pydantic-settings 实际字段双向一致。

    设计 2026-12-07 §3.6：DB 升为真源后，YAML 只在表空的种子阶段参与，
    一致性闸改为校验 DB ↔ pydantic-settings。
    """
    from app.config import _schema

    expected = {item.key for item in items}
    registered = {item.key for item in _schema.items()}

    missing = sorted(registered - expected)
    extra = sorted(expected - registered)
    for key in missing:
        errors.append(f"登记表中 {key} 在元数据里找不到对应条目")
    for key in extra:
        errors.append(f"元数据条目 {key} 未在登记表中登记")

    # 每个登记项必须能解析到一个 pydantic 字段
    from app.config.registry import SETTINGS_SECTIONS

    for item in _schema.items():
        section = SETTINGS_SECTIONS.get(item.section)
        if section is None:
            errors.append(f"登记表分区 {item.section!r} 在 registry 里不存在")
            continue
        if not hasattr(section, item.attr):
            errors.append(f"{item.key} 在 {item.section} 分区里没有对应字段")
```

主流程里取 `items` 的来源改为 `_schema.items()`，并在输出里打印来源：

```python
    print(f"元数据来源：{_schema.catalog_source()}")
```

- [ ] **Step 4: 运行校验**

```bash
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
python scripts/validate_catalog_schema.py
```

Expected: `元数据来源：db`（或 `file`）+ `参数目录与配置项登记表一致：58 个配置项（58 条目录条目）`

- [ ] **Step 5: 提交**

```bash
git add console/backend/scripts/generate_catalog_seed_sql.py console/backend/scripts/validate_catalog_schema.py ../docs/scene/parameter-catalog-seed.sql
git commit -m "refactor(scripts): 播种改幂等，校验闸改为 DB ↔ pydantic-settings"
```

---

## Task 9: 前端 API、类型、权限镜像、i18n

**Files:**
- Create: `console/frontend/src/types/metaCatalog.d.ts`
- Create: `console/frontend/src/api/metaCatalog.ts`
- Modify: `console/frontend/src/utils/permissions.ts`
- Modify: `console/frontend/src/i18n/locales/zh-CN/deploy.ts`
- Modify: `console/frontend/src/i18n/locales/en-US/deploy.ts`

- [ ] **Step 1: 写类型定义**

创建 `console/frontend/src/types/metaCatalog.d.ts`：

```ts
export type MetaCatalogSource = 'parameters' | 'console'

export interface MetaCatalogEntryBase {
  id: number
  catalog_version: string
  stage: string
  name: string
  key: string
  param_type: string
  default_value: string | null
  choices_json: unknown[]
  is_required: boolean
  source_priority: string[]
  effect: string
  exposure: string
  impact: string
  change_cost: string
  risk: string | null
  source_ref: string
  what: string
  created_at: string
  updated_at: string
  is_deleted: boolean
  deleted_at: string | null
}

export interface ParametersEntry extends MetaCatalogEntryBase {
  backend: string | null
  scope: string
  anchor: string
  product_baseline: unknown | null
}

export interface ConsoleEntry extends MetaCatalogEntryBase {
  env_name: string
  minimum: number | null
  maximum: number | null
}

export interface MetaCatalogListResponse<T> {
  source: MetaCatalogSource
  items: T[]
  total: number
  page: number
  pageSize: number
}

export interface MetaCatalogListQuery {
  source: MetaCatalogSource
  stage?: string
  backend?: string
  exposure?: string
  q?: string
  include_deleted?: boolean
  page?: number
  page_size?: number
}
```

- [ ] **Step 2: 写 API 模块**

创建 `console/frontend/src/api/metaCatalog.ts`：

```ts
import { api } from './client'
import type {
  ConsoleEntry,
  MetaCatalogListQuery,
  MetaCatalogListResponse,
  MetaCatalogSource,
  ParametersEntry,
} from '@/types/metaCatalog'

function toQuery(query: MetaCatalogListQuery): string {
  const params = new URLSearchParams()
  params.set('source', query.source)
  for (const [key, value] of Object.entries(query)) {
    if (key === 'source' || value === undefined || value === null || value === '') continue
    params.set(key, String(value))
  }
  return `?${params.toString()}`
}

export const metaCatalogApi = {
  list: <T = ParametersEntry | ConsoleEntry>(query: MetaCatalogListQuery) =>
    api.get<MetaCatalogListResponse<T>>(`/meta-catalog/entries${toQuery(query)}`),

  get: <T = ParametersEntry | ConsoleEntry>(source: MetaCatalogSource, id: number) =>
    api.get<T>(`/meta-catalog/entries/${id}?source=${source}`),

  create: <T = ParametersEntry | ConsoleEntry>(source: MetaCatalogSource, body: Record<string, unknown>) =>
    api.post<T>(`/meta-catalog/entries?source=${source}`, body),

  update: <T = ParametersEntry | ConsoleEntry>(
    source: MetaCatalogSource,
    id: number,
    body: Record<string, unknown>,
  ) => api.put<T>(`/meta-catalog/entries/${id}?source=${source}`, body),

  remove: (source: MetaCatalogSource, id: number) =>
    api.delete<{ id: number; is_deleted: boolean }>(`/meta-catalog/entries/${id}?source=${source}`),

  restore: <T = ParametersEntry | ConsoleEntry>(source: MetaCatalogSource, id: number) =>
    api.post<T>(`/meta-catalog/entries/${id}/restore?source=${source}`, {}),

  exportYaml: (source?: MetaCatalogSource) =>
    api.get<string>(`/meta-catalog/export${source ? `?source=${source}` : ''}`),
}
```

- [ ] **Step 3: 加前端权限镜像**

修改 `console/frontend/src/utils/permissions.ts`——在 `PERMISSION_ROLES` 里追加两条（与后端 `app/core/permissions.py` 保持一致）：

```ts
  // 参数元数据：查询 operator 可看，写仅管理员（与后端 app/core/permissions.py 同步）。
  'console:catalog:query': ['admin', 'operator'],
  'console:catalog:write': ['admin'],
```

- [ ] **Step 4: 加中文文案**

修改 `console/frontend/src/i18n/locales/zh-CN/deploy.ts`——在 `tab` 对象里 `params: '参数',` 之后追加：

```ts
    catalog: '参数元数据',
```

在 `deploy` 根对象里追加 `catalog` 段：

```ts
    catalog: {
      sourceParameters: '引擎参数',
      sourceConsole: '控制台配置',
      searchPlaceholder: '搜索 key / 说明 / 来源',
      stage: '阶段',
      backend: '后端',
      exposure: '暴露级别',
      allStages: '全部阶段',
      allBackends: '全部后端',
      allExposures: '全部暴露级别',
      showDeleted: '显示已删除',
      add: '新增',
      edit: '编辑',
      delete: '删除',
      restore: '恢复',
      deletedTag: '已删除',
      empty: '暂无元数据',
      col: {
        stage: '阶段',
        backend: '后端',
        name: '参数名',
        env: '环境变量',
        type: '类型',
        effect: '生效时机',
        exposure: '暴露级别',
        changeCost: '变更成本',
        actions: '操作',
      },
      group: {
        basic: '基础',
        constraint: '约束',
        semantic: '语义',
        provenance: '溯源',
      },
      field: {
        stage: '阶段',
        name: '参数名',
        backend: '后端',
        env: '环境变量',
        type: '类型',
        default: '默认值',
        choices: '可选值',
        minimum: '最小值',
        maximum: '最大值',
        required: '必填',
        sourcePriority: '来源优先级',
        effect: '生效时机',
        exposure: '暴露级别',
        impact: '影响面',
        changeCost: '变更成本',
        risk: '风险',
        what: '说明',
        scope: '作用域',
        sourceRef: '来源位置',
        anchor: '锚点',
        productBaseline: '产品基线',
      },
      readonlyHint: '由后端维护，不可编辑',
      defaultHint: '仅影响元数据展示；值链路第二级仍读 YAML 的 default',
      deleteConfirm: '确认删除「{key}」？软删除，可随时恢复。',
      save: '保存',
      cancel: '取消',
      export: '导出 YAML',
      created: '已新增',
      updated: '已保存',
      deleted: '已删除',
      restored: '已恢复',
      exportFailed: '导出失败',
      loadFailed: '加载元数据失败',
    },
```

- [ ] **Step 5: 加英文文案**

修改 `console/frontend/src/i18n/locales/en-US/deploy.ts`——`tab` 对象里 `params: 'Params',` 之后追加：

```ts
    catalog: 'Param Metadata',
```

追加 `catalog` 段（与中文键完全对齐）：

```ts
    catalog: {
      sourceParameters: 'Engine Params',
      sourceConsole: 'Console Config',
      searchPlaceholder: 'Search key / description / source',
      stage: 'Stage',
      backend: 'Backend',
      exposure: 'Exposure',
      allStages: 'All stages',
      allBackends: 'All backends',
      allExposures: 'All exposures',
      showDeleted: 'Show deleted',
      add: 'Add',
      edit: 'Edit',
      delete: 'Delete',
      restore: 'Restore',
      deletedTag: 'Deleted',
      empty: 'No metadata',
      col: {
        stage: 'Stage',
        backend: 'Backend',
        name: 'Name',
        env: 'Env var',
        type: 'Type',
        effect: 'Effect',
        exposure: 'Exposure',
        changeCost: 'Change cost',
        actions: 'Actions',
      },
      group: {
        basic: 'Basic',
        constraint: 'Constraints',
        semantic: 'Semantics',
        provenance: 'Provenance',
      },
      field: {
        stage: 'Stage',
        name: 'Name',
        backend: 'Backend',
        env: 'Env var',
        type: 'Type',
        default: 'Default',
        choices: 'Choices',
        minimum: 'Minimum',
        maximum: 'Maximum',
        required: 'Required',
        sourcePriority: 'Source priority',
        effect: 'Effect',
        exposure: 'Exposure',
        impact: 'Impact',
        changeCost: 'Change cost',
        risk: 'Risk',
        what: 'Description',
        scope: 'Scope',
        sourceRef: 'Source ref',
        anchor: 'Anchor',
        productBaseline: 'Product baseline',
      },
      readonlyHint: 'Maintained by backend, not editable',
      defaultHint: 'Affects metadata display only; value tier 2 still reads YAML default',
      deleteConfirm: 'Delete "{key}"? Soft delete, restorable anytime.',
      save: 'Save',
      cancel: 'Cancel',
      export: 'Export YAML',
      created: 'Created',
      updated: 'Saved',
      deleted: 'Deleted',
      restored: 'Restored',
      exportFailed: 'Export failed',
      loadFailed: 'Failed to load metadata',
    },
```

- [ ] **Step 6: 类型检查**

```bash
cd console/frontend
npm run type-check
```

Expected: 无错误

- [ ] **Step 7: 提交**

```bash
git add console/frontend/src/types/metaCatalog.d.ts console/frontend/src/api/metaCatalog.ts console/frontend/src/utils/permissions.ts console/frontend/src/i18n/locales/zh-CN/deploy.ts console/frontend/src/i18n/locales/en-US/deploy.ts
git commit -m "feat(fe): 新增 metaCatalog API、类型、权限镜像与双语文案"
```

---

## Task 10: `CatalogEntryDrawer.vue` 抽屉表单

**Files:**
- Create: `console/frontend/src/components/deploy/CatalogEntryDrawer.vue`
- Test: `console/frontend/src/components/deploy/CatalogEntryDrawer.spec.ts`

- [ ] **Step 1: 写失败的测试**

创建 `console/frontend/src/components/deploy/CatalogEntryDrawer.spec.ts`：

```ts
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import CatalogEntryDrawer from './CatalogEntryDrawer.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

function mountDrawer(props: Record<string, unknown>) {
  return mount(CatalogEntryDrawer, {
    props: { open: true, mode: 'create', source: 'parameters', ...props },
    global: { plugins: [i18n], stubs: { 'a-drawer': { template: '<div><slot /></div>' } } },
  })
}

describe('CatalogEntryDrawer', () => {
  it('parameters 段渲染 backend 字段，不渲染 env 字段', () => {
    const wrapper = mountDrawer({})
    expect(wrapper.find('[data-test="field-backend"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-env_name"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="field-minimum"]').exists()).toBe(false)
  })

  it('console 段渲染 env_name 与 minimum/maximum，不渲染 backend', () => {
    const wrapper = mountDrawer({ source: 'console' })
    expect(wrapper.find('[data-test="field-env_name"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-minimum"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-maximum"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-backend"]').exists()).toBe(false)
  })

  it('只读字段不渲染输入框', () => {
    const wrapper = mountDrawer({})
    expect(wrapper.find('[data-test="field-catalog_version"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="field-generated_from"]').exists()).toBe(false)
  })

  it('edit 模式回填初始值', () => {
    const wrapper = mountDrawer({
      mode: 'edit',
      initial: { stage: 'llm', name: 'model_name', backend: 'qwen3', param_type: 'string' },
    })
    expect((wrapper.find('[data-test="field-name"]').element as HTMLInputElement).value).toBe('model_name')
  })

  it('必填缺失时不提交并显示错误', async () => {
    const wrapper = mountDrawer({})
    await wrapper.find('[data-test="submit"]').trigger('click')
    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.find('[data-test="error"]').exists()).toBe(true)
  })

  it('console 段 env_name 缺失时不提交', async () => {
    const wrapper = mountDrawer({
      source: 'console',
      initial: { stage: 'console', name: 'lb_mode', param_type: 'string', effect: 'hot', exposure: 'basic' },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('提交时 choices 与 source_priority 转成数组', async () => {
    const wrapper = mountDrawer({
      initial: {
        stage: 'llm',
        name: 'model_name',
        backend: 'qwen3',
        param_type: 'string',
        effect: 'hot',
        exposure: 'basic',
        choices_json: ['a', 'b'],
        source_priority: ['db', 'env'],
      },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    const payload = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
    expect(payload.choices_json).toEqual(['a', 'b'])
    expect(payload.source_priority).toEqual(['db', 'env'])
  })

  it('提交时剔除只读字段', async () => {
    const wrapper = mountDrawer({
      mode: 'edit',
      initial: {
        id: 7,
        stage: 'llm',
        name: 'model_name',
        backend: 'qwen3',
        param_type: 'string',
        effect: 'hot',
        exposure: 'basic',
        catalog_version: 's2s-parameter-catalog-v1',
        generated_from: 'x',
        created_at: '2026-12-07T00:00:00Z',
        updated_at: '2026-12-07T00:00:00Z',
        is_deleted: false,
      },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    const payload = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
    expect(payload).not.toHaveProperty('id')
    expect(payload).not.toHaveProperty('catalog_version')
    expect(payload).not.toHaveProperty('created_at')
    expect(payload).not.toHaveProperty('is_deleted')
  })

  it('cancel 发出 close 事件', async () => {
    const wrapper = mountDrawer({})
    await wrapper.find('[data-test="cancel"]').trigger('click')
    expect(wrapper.emitted('close')).toBeTruthy()
  })
})
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/frontend
npx vitest run src/components/deploy/CatalogEntryDrawer.spec.ts
```

Expected: FAIL — 无法解析 `./CatalogEntryDrawer.vue`

- [ ] **Step 3: 写组件**

创建 `console/frontend/src/components/deploy/CatalogEntryDrawer.vue`：

```vue
<template>
  <a-drawer
    :open="open"
    :title="mode === 'create' ? t('deploy.catalog.add') : t('deploy.catalog.edit')"
    width="520"
    placement="right"
    :mask-closable="false"
    @close="emit('close')"
  >
    <div v-if="error" class="tip error" data-test="error">{{ error }}</div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.basic') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.stage') }}</span>
        <input v-model.trim="form.stage" class="inp" data-test="field-stage" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.name') }}</span>
        <input v-model.trim="form.name" class="inp" data-test="field-name" />
      </label>
      <label v-if="source === 'parameters'">
        <span>{{ t('deploy.catalog.field.backend') }}</span>
        <input v-model.trim="form.backend" class="inp" data-test="field-backend" />
      </label>
      <label v-else>
        <span>{{ t('deploy.catalog.field.env') }}</span>
        <input v-model.trim="form.env_name" class="inp" data-test="field-env_name" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.type') }}</span>
        <select v-model="form.param_type" class="inp" data-test="field-param_type">
          <option v-for="tp in PARAM_TYPES" :key="tp" :value="tp">{{ tp }}</option>
        </select>
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.constraint') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.default') }}</span>
        <input v-model="form.default_value" class="inp" data-test="field-default_value" />
        <em class="hint">{{ t('deploy.catalog.defaultHint') }}</em>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.choices') }}</span>
        <input v-model="choicesText" class="inp" data-test="field-choices" placeholder="a, b, c" />
      </label>
      <template v-if="source === 'console'">
        <label>
          <span>{{ t('deploy.catalog.field.minimum') }}</span>
          <input v-model.number="form.minimum" class="inp" data-test="field-minimum" />
        </label>
        <label>
          <span>{{ t('deploy.catalog.field.maximum') }}</span>
          <input v-model.number="form.maximum" class="inp" data-test="field-maximum" />
        </label>
      </template>
      <label class="row">
        <input v-model="form.is_required" type="checkbox" data-test="field-is_required" />
        <span>{{ t('deploy.catalog.field.required') }}</span>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.sourcePriority') }}</span>
        <input v-model="priorityText" class="inp" data-test="field-source_priority" placeholder="db, env, default" />
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.semantic') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.effect') }}</span>
        <select v-model="form.effect" class="inp" data-test="field-effect">
          <option v-for="ef in EFFECTS" :key="ef" :value="ef">{{ ef }}</option>
        </select>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.exposure') }}</span>
        <select v-model="form.exposure" class="inp" data-test="field-exposure">
          <option v-for="ex in EXPOSURES" :key="ex" :value="ex">{{ ex }}</option>
        </select>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.impact') }}</span>
        <input v-model="form.impact" class="inp" data-test="field-impact" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.changeCost') }}</span>
        <input v-model="form.change_cost" class="inp" data-test="field-change_cost" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.risk') }}</span>
        <textarea v-model="form.risk" class="inp" rows="2" data-test="field-risk" />
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.provenance') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.what') }}</span>
        <input v-model="form.what" class="inp" data-test="field-what" />
      </label>
      <template v-if="source === 'parameters'">
        <label>
          <span>{{ t('deploy.catalog.field.scope') }}</span>
          <input v-model="form.scope" class="inp" data-test="field-scope" />
        </label>
        <label>
          <span>{{ t('deploy.catalog.field.anchor') }}</span>
          <input v-model="form.anchor" class="inp" data-test="field-anchor" />
        </label>
      </template>
      <label>
        <span>{{ t('deploy.catalog.field.sourceRef') }}</span>
        <input v-model="form.source_ref" class="inp" data-test="field-source_ref" />
      </label>
    </div>

    <template #footer>
      <div class="foot">
        <button class="btn" data-test="cancel" @click="emit('close')">
          {{ t('deploy.catalog.cancel') }}
        </button>
        <button class="btn primary" data-test="submit" @click="submit">
          {{ t('deploy.catalog.save') }}
        </button>
      </div>
    </template>
  </a-drawer>
</template>

<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MetaCatalogSource } from '@/types/metaCatalog'

const PARAM_TYPES = ['string', 'integer', 'float', 'boolean', 'array', 'object', 'fixed', 'list']
const EFFECTS = ['startup', 'hot', 'both']
const EXPOSURES = ['basic', 'advanced', 'expert', 'ops']
const READONLY = ['id', 'key', 'catalog_version', 'generated_from', 'generated_at', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

const props = defineProps<{
  open: boolean
  mode: 'create' | 'edit'
  source: MetaCatalogSource
  initial?: Record<string, unknown>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submit', payload: Record<string, unknown>): void
}>()

const { t } = useI18n()

const form = reactive<Record<string, any>>({})
const choicesText = ref('')
const priorityText = ref('')
const error = ref('')

function reset() {
  Object.keys(form).forEach((key) => delete form[key])
  const seed = props.initial ?? {}
  for (const [key, value] of Object.entries(seed)) {
    if (!READONLY.includes(key)) form[key] = value
  }
  form.param_type ??= 'string'
  form.effect ??= 'hot'
  form.exposure ??= 'basic'
  form.is_required ??= false
  form.choices_json ??= []
  form.source_priority ??= []
  if (props.source === 'console') {
    form.env_name ??= ''
    form.minimum ??= null
    form.maximum ??= null
  } else {
    form.backend ??= null
    form.scope ??= ''
    form.anchor ??= ''
  }
  choicesText.value = (form.choices_json as unknown[]).join(', ')
  priorityText.value = (form.source_priority as string[]).join(', ')
  error.value = ''
}

watch(() => [props.open, props.mode, props.source, props.initial], reset, { immediate: true, deep: true })

function splitText(text: string): string[] {
  return text
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
}

function submit() {
  error.value = ''
  if (!form.stage || !form.name) {
    error.value = `${t('deploy.catalog.field.stage')} / ${t('deploy.catalog.field.name')} 必填`
    return
  }
  if (props.source === 'console' && !form.env_name) {
    error.value = `${t('deploy.catalog.field.env')} 必填`
    return
  }
  if (form.minimum != null && form.maximum != null && Number(form.minimum) > Number(form.maximum)) {
    error.value = 'minimum 不得大于 maximum'
    return
  }

  const payload: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(form)) {
    if (READONLY.includes(key)) continue
    payload[key] = value
  }
  payload.choices_json = splitText(choicesText.value)
  payload.source_priority = splitText(priorityText.value)
  if (props.source === 'console') {
    payload.minimum = form.minimum === '' ? null : form.minimum
    payload.maximum = form.maximum === '' ? null : form.maximum
  } else {
    payload.backend = form.backend === '' ? null : form.backend
  }
  emit('submit', payload)
}
</script>

<style scoped>
.group {
  margin-bottom: 18px;
}
.group h4 {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--muted, #8b93a7);
  font-weight: 600;
}
.group label {
  display: block;
  margin-bottom: 10px;
}
.group label > span {
  display: block;
  font-size: 12px;
  margin-bottom: 4px;
}
.group label.row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.group label.row > span {
  margin: 0;
}
.inp {
  width: 100%;
  padding: 6px 8px;
  font-size: 13px;
  border: 1px solid var(--line, #2b3040);
  border-radius: 4px;
  background: transparent;
  color: inherit;
}
.hint {
  display: block;
  margin-top: 3px;
  font-size: 11px;
  font-style: normal;
  color: var(--muted, #8b93a7);
}
.tip.error {
  padding: 8px 10px;
  margin-bottom: 12px;
  border-radius: 4px;
  font-size: 12px;
  background: rgba(239, 68, 68, 0.12);
  color: #f87171;
}
.foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.btn {
  padding: 6px 14px;
  font-size: 13px;
  border-radius: 4px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.btn.primary {
  background: #3b82f6;
  border-color: #3b82f6;
  color: #fff;
}
</style>
```

- [ ] **Step 4: 运行测试确认通过**

```bash
cd console/frontend
npx vitest run src/components/deploy/CatalogEntryDrawer.spec.ts
```

Expected: 9 passed

- [ ] **Step 5: 提交**

```bash
git add console/frontend/src/components/deploy/CatalogEntryDrawer.vue console/frontend/src/components/deploy/CatalogEntryDrawer.spec.ts
git commit -m "feat(fe): 新增 CatalogEntryDrawer 元数据新增/编辑抽屉"
```

---

## Task 11: `DeployCatalogTab.vue` Tab 主体

**Files:**
- Create: `console/frontend/src/components/deploy/DeployCatalogTab.vue`
- Test: `console/frontend/src/components/deploy/DeployCatalogTab.spec.ts`

- [ ] **Step 1: 写失败的测试**

创建 `console/frontend/src/components/deploy/DeployCatalogTab.spec.ts`：

```ts
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import DeployCatalogTab from './DeployCatalogTab.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'
import { metaCatalogApi } from '@/api/metaCatalog'

vi.mock('@/api/metaCatalog', () => ({
  metaCatalogApi: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    restore: vi.fn(),
    exportYaml: vi.fn(),
  },
}))

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

const PARAMS_ROWS = [
  { id: 1, stage: 'llm', backend: 'qwen3', name: 'model_name', key: 'llm.model_name', param_type: 'string', effect: 'hot', exposure: 'basic', change_cost: 'low', is_deleted: false },
]
const CONSOLE_ROWS = [
  { id: 2, stage: 'console', name: 'lb_mode', key: 'console.lb_mode', env_name: 'LB_MODE', param_type: 'string', effect: 'hot', exposure: 'basic', is_deleted: false },
]

function mountTab(role = 'admin') {
  const pinia = createPinia()
  setActivePinia(pinia)
  return mount(DeployCatalogTab, {
    global: { plugins: [i18n, pinia], stubs: { CatalogEntryDrawer: true } },
    props: { role },
  })
}

describe('DeployCatalogTab', () => {
  beforeEach(() => {
    vi.mocked(metaCatalogApi.list).mockImplementation(async (query: any) => ({
      source: query.source,
      items: query.source === 'parameters' ? PARAMS_ROWS : CONSOLE_ROWS,
      total: 1,
      page: 1,
      pageSize: 50,
    }))
  })

  it('默认加载 parameters 段', async () => {
    const wrapper = mountTab()
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ source: 'parameters' }))
    expect(wrapper.text()).toContain('llm.model_name')
  })

  it('parameters 段表头含 backend 不含 env', async () => {
    const wrapper = mountTab()
    await flushPromises()
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toContain('后端')
    expect(headers).not.toContain('环境变量')
  })

  it('切到 console 段后表头含 env 不含 backend', async () => {
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="src-console"]').trigger('click')
    await flushPromises()
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toContain('环境变量')
    expect(headers).not.toContain('后端')
    expect(wrapper.text()).toContain('console.lb_mode')
  })

  it('admin 渲染新增与行内写按钮', async () => {
    const wrapper = mountTab('admin')
    await flushPromises()
    expect(wrapper.find('[data-test="add"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="delete-1"]').exists()).toBe(true)
  })

  it('operator 不渲染写按钮', async () => {
    const wrapper = mountTab('operator')
    await flushPromises()
    expect(wrapper.find('[data-test="add"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="delete-1"]').exists()).toBe(false)
  })

  it('筛选 stage 触发重新查询', async () => {
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="filter-stage"]').setValue('tts')
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ stage: 'tts' }))
  })

  it('搜索框防抖后触发查询', async () => {
    vi.useFakeTimers()
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="filter-q"]').setValue('model')
    vi.advanceTimersByTime(400)
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ q: 'model' }))
    vi.useRealTimers()
  })

  it('打开已删除开关后 include_deleted 传 true', async () => {
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="toggle-deleted"]').setValue(true)
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ include_deleted: true }))
  })

  it('软删行渲染恢复按钮而非编辑删除', async () => {
    vi.mocked(metaCatalogApi.list).mockResolvedValue({
      source: 'parameters',
      items: [{ ...PARAMS_ROWS[0], is_deleted: true }],
      total: 1,
      page: 1,
      pageSize: 50,
    } as any)
    const wrapper = mountTab()
    await flushPromises()
    expect(wrapper.find('[data-test="restore-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(false)
  })

  it('点击删除触发 remove 并刷新', async () => {
    vi.mocked(metaCatalogApi.remove).mockResolvedValue({ id: 1, is_deleted: true } as any)
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="delete-1"]').trigger('click')
    await flushPromises()
    expect(metaCatalogApi.remove).toHaveBeenCalledWith('parameters', 1)
    expect(metaCatalogApi.list).toHaveBeenCalled()
  })

  it('点击恢复触发 restore 并刷新', async () => {
    vi.mocked(metaCatalogApi.list).mockResolvedValue({
      source: 'parameters',
      items: [{ ...PARAMS_ROWS[0], is_deleted: true }],
      total: 1,
      page: 1,
      pageSize: 50,
    } as any)
    vi.mocked(metaCatalogApi.restore).mockResolvedValue(PARAMS_ROWS[0] as any)
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="restore-1"]').trigger('click')
    await flushPromises()
    expect(metaCatalogApi.restore).toHaveBeenCalledWith('parameters', 1)
  })

  it('新增成功后刷新列表', async () => {
    vi.mocked(metaCatalogApi.create).mockResolvedValue(PARAMS_ROWS[0] as any)
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="add"]').trigger('click')
    const drawer = wrapper.findComponent({ name: 'CatalogEntryDrawer' })
    await drawer.vm.$emit('submit', { stage: 'llm', name: 'x', param_type: 'string', effect: 'hot', exposure: 'basic' })
    await flushPromises()
    expect(metaCatalogApi.create).toHaveBeenCalledWith('parameters', expect.objectContaining({ name: 'x' }))
  })

  it('接口失败时显示错误提示', async () => {
    vi.mocked(metaCatalogApi.list).mockRejectedValue(new Error('boom'))
    const wrapper = mountTab()
    await flushPromises()
    expect(wrapper.find('[data-test="load-error"]').exists()).toBe(true)
  })
})
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/frontend
npx vitest run src/components/deploy/DeployCatalogTab.spec.ts
```

Expected: FAIL — 无法解析 `./DeployCatalogTab.vue`

- [ ] **Step 3: 写组件**

创建 `console/frontend/src/components/deploy/DeployCatalogTab.vue`：

```vue
<template>
  <section class="catalog">
    <div class="srcbar">
      <button
        class="pill"
        :class="{ on: src === 'parameters' }"
        data-test="src-parameters"
        @click="switchSource('parameters')"
      >
        {{ t('deploy.catalog.sourceParameters') }}
      </button>
      <button
        class="pill"
        :class="{ on: src === 'console' }"
        data-test="src-console"
        @click="switchSource('console')"
      >
        {{ t('deploy.catalog.sourceConsole') }}
      </button>
      <span class="grow" />
      <span class="tip">{{ total }} 条</span>
      <button v-if="canWrite" class="btn" data-test="export" @click="onExport">
        {{ t('deploy.catalog.export') }}
      </button>
      <button v-if="canWrite" class="btn primary" data-test="add" @click="openCreate">
        {{ t('deploy.catalog.add') }}
      </button>
    </div>

    <div class="filters">
      <input
        v-model="q"
        class="inp search"
        :placeholder="t('deploy.catalog.searchPlaceholder')"
        data-test="filter-q"
      />
      <select v-model="stage" class="inp" data-test="filter-stage">
        <option value="">{{ t('deploy.catalog.allStages') }}</option>
        <option v-for="s in stageOptions" :key="s" :value="s">{{ s }}</option>
      </select>
      <select v-if="src === 'parameters'" v-model="backend" class="inp" data-test="filter-backend">
        <option value="">{{ t('deploy.catalog.allBackends') }}</option>
        <option v-for="b in backendOptions" :key="b" :value="b">{{ b }}</option>
      </select>
      <select v-model="exposure" class="inp" data-test="filter-exposure">
        <option value="">{{ t('deploy.catalog.allExposures') }}</option>
        <option v-for="e in EXPOSURES" :key="e" :value="e">{{ e }}</option>
      </select>
      <label class="chk">
        <input v-model="includeDeleted" type="checkbox" data-test="toggle-deleted" />
        <span>{{ t('deploy.catalog.showDeleted') }}</span>
      </label>
    </div>

    <div v-if="loadError" class="tip error" data-test="load-error">{{ loadError }}</div>

    <table class="tbl">
      <thead>
        <tr>
          <th>{{ t('deploy.catalog.col.stage') }}</th>
          <th v-if="src === 'parameters'">{{ t('deploy.catalog.col.backend') }}</th>
          <th>{{ t('deploy.catalog.col.name') }}</th>
          <th v-if="src === 'console'">{{ t('deploy.catalog.col.env') }}</th>
          <th>{{ t('deploy.catalog.col.type') }}</th>
          <th>{{ t('deploy.catalog.col.effect') }}</th>
          <th>{{ t('deploy.catalog.col.exposure') }}</th>
          <th v-if="src === 'parameters'">{{ t('deploy.catalog.col.changeCost') }}</th>
          <th v-if="canWrite">{{ t('deploy.catalog.col.actions') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id" :class="{ sel: row.is_deleted }">
          <td>{{ row.stage }}</td>
          <td v-if="src === 'parameters'">{{ row.backend ?? '—' }}</td>
          <td>
            {{ row.name }}
            <span v-if="row.is_deleted" class="tag">{{ t('deploy.catalog.deletedTag') }}</span>
          </td>
          <td v-if="src === 'console'">{{ row.env_name }}</td>
          <td>{{ row.param_type }}</td>
          <td>{{ row.effect }}</td>
          <td>{{ row.exposure }}</td>
          <td v-if="src === 'parameters'">{{ row.change_cost || '—' }}</td>
          <td v-if="canWrite" class="ops">
            <template v-if="row.is_deleted">
              <a class="link" :data-test="`restore-${row.id}`" @click="onRestore(row)">
                {{ t('deploy.catalog.restore') }}
              </a>
            </template>
            <template v-else>
              <a class="link" :data-test="`edit-${row.id}`" @click="openEdit(row)">
                {{ t('deploy.catalog.edit') }}
              </a>
              <a class="link danger" :data-test="`delete-${row.id}`" @click="onDelete(row)">
                {{ t('deploy.catalog.delete') }}
              </a>
            </template>
          </td>
        </tr>
        <tr v-if="!rows.length && !loading">
          <td :colspan="colSpan" class="empty">{{ t('deploy.catalog.empty') }}</td>
        </tr>
      </tbody>
    </table>

    <div class="pager">
      <button class="btn" :disabled="page <= 1" data-test="prev" @click="page--">‹</button>
      <span class="tip">{{ page }} / {{ pageCount }}</span>
      <button class="btn" :disabled="page >= pageCount" data-test="next" @click="page++">›</button>
    </div>

    <CatalogEntryDrawer
      :open="drawerOpen"
      :mode="drawerMode"
      :source="src"
      :initial="drawerInitial"
      @close="drawerOpen = false"
      @submit="onSubmit"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'
import { metaCatalogApi } from '@/api/metaCatalog'
import CatalogEntryDrawer from './CatalogEntryDrawer.vue'
import type { MetaCatalogSource } from '@/types/metaCatalog'

const EXPOSURES = ['basic', 'advanced', 'expert', 'ops']
const PAGE_SIZE = 50
const STAGES = {
  parameters: ['client', 'deploy', 'env', 'llm', 'runtime', 'server', 'stt', 'tts', 'vad'],
  console: ['allocator', 'console', 'demo', 'app', 'bootstrap'],
}
const BACKENDS = [
  'qwen3',
  'openai_compatible',
  'responses-api',
  'voxcpm2',
  'edge-tts',
  'kokoro',
  'sherpa-onnx',
  'silero',
  'webrtcvad',
]

const props = defineProps<{ role: string }>()

const { t } = useI18n()

const src = ref<MetaCatalogSource>('parameters')
const q = ref('')
const stage = ref('')
const backend = ref('')
const exposure = ref('')
const includeDeleted = ref(false)
const page = ref(1)
const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const loadError = ref('')

const drawerOpen = ref(false)
const drawerMode = ref<'create' | 'edit'>('create')
const drawerInitial = ref<Record<string, unknown> | undefined>(undefined)
const editingId = ref<number | null>(null)

const canWrite = computed(() => props.role === 'admin')
const stageOptions = computed(() => STAGES[src.value])
const backendOptions = computed(() => BACKENDS)
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const colSpan = computed(() => {
  let count = 6 // stage / name / type / effect / exposure + 操作或补位
  if (src.value === 'parameters') count += 2
  if (src.value === 'console') count += 1
  if (!canWrite.value) count -= 1
  return count
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const res = await metaCatalogApi.list<any>({
      source: src.value,
      stage: stage.value || undefined,
      backend: src.value === 'parameters' ? backend.value || undefined : undefined,
      exposure: exposure.value || undefined,
      q: q.value || undefined,
      include_deleted: includeDeleted.value,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    rows.value = res.items
    total.value = res.total
  } catch (err) {
    loadError.value = `${t('deploy.catalog.loadFailed')}：${(err as Error).message}`
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function switchSource(next: MetaCatalogSource) {
  if (src.value === next) return
  src.value = next
  stage.value = ''
  backend.value = ''
  page.value = 1
}

let qTimer: ReturnType<typeof setTimeout> | undefined
watch(q, () => {
  clearTimeout(qTimer)
  qTimer = setTimeout(() => {
    page.value = 1
    load()
  }, 300)
})

watch([src, stage, backend, exposure, includeDeleted, page], load, { immediate: true })

function openCreate() {
  drawerMode.value = 'create'
  editingId.value = null
  drawerInitial.value = undefined
  drawerOpen.value = true
}

function openEdit(row: any) {
  drawerMode.value = 'edit'
  editingId.value = row.id
  drawerInitial.value = row
  drawerOpen.value = true
}

async function onSubmit(payload: Record<string, unknown>) {
  try {
    if (drawerMode.value === 'create') {
      await metaCatalogApi.create(src.value, payload)
      message.success(t('deploy.catalog.created'))
    } else if (editingId.value !== null) {
      await metaCatalogApi.update(src.value, editingId.value, payload)
      message.success(t('deploy.catalog.updated'))
    }
    drawerOpen.value = false
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onDelete(row: any) {
  if (!window.confirm(t('deploy.catalog.deleteConfirm', { key: row.key }))) return
  try {
    await metaCatalogApi.remove(src.value, row.id)
    message.success(t('deploy.catalog.deleted'))
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onRestore(row: any) {
  try {
    await metaCatalogApi.restore(src.value, row.id)
    message.success(t('deploy.catalog.restored'))
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onExport() {
  try {
    const text = await metaCatalogApi.exportYaml(src.value)
    const blob = new Blob([text], { type: 'application/x-yaml' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `parameter-catalog-${src.value}.yaml`
    link.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    message.error(`${t('deploy.catalog.exportFailed')}：${(err as Error).message}`)
  }
}
</script>

<style scoped>
.catalog {
  padding: 12px 0;
}
.srcbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.pill {
  padding: 4px 14px;
  font-size: 12px;
  border-radius: 12px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.pill.on {
  border-color: #3b82f6;
  color: #60a5fa;
}
.grow {
  flex: 1;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.inp {
  padding: 5px 8px;
  font-size: 12px;
  border: 1px solid var(--line, #2b3040);
  border-radius: 4px;
  background: transparent;
  color: inherit;
}
.inp.search {
  flex: 1;
  min-width: 180px;
}
.chk {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
}
.tbl {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.tbl th,
.tbl td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line, #232735);
}
.tbl th {
  color: var(--muted, #8b93a7);
  font-weight: 500;
}
.tbl tr.sel td {
  text-decoration: line-through;
  opacity: 0.6;
}
.tag {
  margin-left: 6px;
  padding: 1px 6px;
  font-size: 10px;
  border-radius: 8px;
  background: rgba(239, 68, 68, 0.15);
  color: #f87171;
  text-decoration: none;
  display: inline-block;
}
.ops {
  display: flex;
  gap: 10px;
}
.link {
  color: #60a5fa;
  cursor: pointer;
  text-decoration: none;
}
.link.danger {
  color: #f87171;
}
.empty {
  text-align: center;
  color: var(--muted, #8b93a7);
  padding: 24px 0;
}
.pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 12px;
}
.btn {
  padding: 4px 12px;
  font-size: 12px;
  border-radius: 4px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn.primary {
  background: #3b82f6;
  border-color: #3b82f6;
  color: #fff;
}
.tip {
  font-size: 12px;
  color: var(--muted, #8b93a7);
}
.tip.error {
  padding: 8px 10px;
  margin-bottom: 12px;
  border-radius: 4px;
  background: rgba(239, 68, 68, 0.12);
  color: #f87171;
}
</style>
```

- [ ] **Step 4: 运行测试确认通过**

```bash
cd console/frontend
npx vitest run src/components/deploy/DeployCatalogTab.spec.ts
```

Expected: 13 passed

- [ ] **Step 5: 提交**

```bash
git add console/frontend/src/components/deploy/DeployCatalogTab.vue console/frontend/src/components/deploy/DeployCatalogTab.spec.ts
git commit -m "feat(fe): 新增 DeployCatalogTab 元数据管理主体"
```

---

## Task 12: DeployView 集成第 5 Tab

**Files:**
- Modify: `console/frontend/src/views/DeployView.vue`
- Test: `console/frontend/src/views/DeployView.tab.spec.ts`

- [ ] **Step 1: 写失败的测试**

创建 `console/frontend/src/views/DeployView.tab.spec.ts`：

```ts
import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import DeployView from './DeployView.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'

vi.mock('@/api/metaCatalog', () => ({
  metaCatalogApi: {
    list: vi.fn().mockResolvedValue({ source: 'parameters', items: [], total: 0, page: 1, pageSize: 50 }),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    restore: vi.fn(),
    exportYaml: vi.fn(),
  },
}))

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/console/deploy', component: DeployView }],
  })
}

async function mountView(role = 'admin') {
  const router = makeRouter()
  await router.push('/console/deploy')
  await router.isReady()
  const wrapper = mount(DeployView, {
    global: {
      plugins: [i18n, createPinia(), router],
      stubs: {
        DeployPipelinesTab: true,
        DeployServicesTab: true,
        DeployModelsTab: true,
        DeployParamsTab: true,
        CatalogEntryDrawer: true,
      },
    },
    provide: { role },
  })
  await flushPromises()
  return { wrapper, router }
}

describe('DeployView Tab 集成', () => {
  it('tabbar 有 5 个 Tab', async () => {
    const { wrapper } = await mountView()
    expect(wrapper.findAll('[role="tab"]')).toHaveLength(5)
  })

  it('点击 catalog Tab 后路由 query.tab 同步', async () => {
    const { wrapper, router } = await mountView()
    await wrapper.find('[data-test="tab-catalog"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query.tab).toBe('catalog')
  })

  it('catalog Tab 下隐藏机器选择器与 profile 选择器', async () => {
    const { wrapper } = await mountView()
    await wrapper.find('[data-test="tab-catalog"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="machine-select"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="profile-select"]').exists()).toBe(false)
  })

  it('非 catalog Tab 下仍显示机器与 profile 选择器', async () => {
    const { wrapper } = await mountView()
    expect(wrapper.find('[data-test="machine-select"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="profile-select"]').exists()).toBe(true)
  })

  it('切走再切回 catalog 保留组件状态', async () => {
    const { wrapper } = await mountView()
    await wrapper.find('[data-test="tab-catalog"]').trigger('click')
    await flushPromises()
    const catalogBefore = wrapper.findComponent({ name: 'DeployCatalogTab' })
    await wrapper.find('[data-test="tab-params"]').trigger('click')
    await flushPromises()
    await wrapper.find('[data-test="tab-catalog"]').trigger('click')
    await flushPromises()
    const catalogAfter = wrapper.findComponent({ name: 'DeployCatalogTab' })
    // v-show / KeepAlive 下组件实例不重建，筛选与分页状态才能保留。
    expect(catalogAfter.vm).toBe(catalogBefore.vm)
  })

  it('URL 直接带 tab=catalog 时初始就在 catalog', async () => {
    const router = makeRouter()
    await router.push('/console/deploy?tab=catalog')
    await router.isReady()
    const wrapper = mount(DeployView, {
      global: { plugins: [i18n, createPinia(), router], stubs: { DeployCatalogTab: true } },
    })
    await flushPromises()
    expect(wrapper.find('[data-test="tab-catalog"]').classes()).toContain('active')
  })
})
```

- [ ] **Step 2: 运行测试确认失败**

```bash
cd console/frontend
npx vitest run src/views/DeployView.tab.spec.ts
```

Expected: FAIL — 找不到 `[data-test="tab-catalog"]`

- [ ] **Step 3: 改 DeployView**

修改 `console/frontend/src/views/DeployView.vue`：

1. import 区追加：

```ts
import DeployCatalogTab from '@/components/deploy/DeployCatalogTab.vue'
```

2. tabbar（第 643-649 行附近）在 `params` 按钮之后追加第 5 个按钮，并给现有 4 个按钮补 `data-test`：

```html
        <button
          class="tabbtn"
          :class="{ active: tab === 'pipeline' }"
          role="tab"
          data-test="tab-pipeline"
          @click="tab = 'pipeline'"
        >
          {{ t('deploy.tab.pipeline') }}
        </button>
        <button
          class="tabbtn"
          :class="{ active: tab === 'services' }"
          role="tab"
          data-test="tab-services"
          @click="tab = 'services'"
        >
          {{ t('deploy.tab.services') }}
        </button>
        <button
          class="tabbtn"
          :class="{ active: tab === 'models' }"
          role="tab"
          data-test="tab-models"
          @click="tab = 'models'"
        >
          {{ t('deploy.tab.models') }}
        </button>
        <button
          class="tabbtn"
          :class="{ active: tab === 'params' }"
          role="tab"
          data-test="tab-params"
          @click="tab = 'params'"
        >
          {{ t('deploy.tab.params') }}
        </button>
        <button
          class="tabbtn"
          :class="{ active: tab === 'catalog' }"
          role="tab"
          data-test="tab-catalog"
          @click="tab = 'catalog'"
        >
          {{ t('deploy.tab.catalog') }}
        </button>
```

3. 机器选择器与 profile 选择器的**外层容器**加 `v-show="tab !== 'catalog'"`，两个 `<select>` 各自加 `data-test`。容器内的 `<option>` 列表与现有绑定保持原样，只改属性：

```html
      <div v-show="tab !== 'catalog'" class="toolbar">
        <!-- 保留原有的 <option v-for=...> 列表与 v-model 绑定不变，只在 select 上加 data-test -->
        <select v-model="machineId" class="inp" data-test="machine-select">/* 原有 option 列表不动 */</select>
        <select v-model="profile" class="inp" data-test="profile-select">/* 原有 option 列表不动 */</select>
      </div>
```

**用 `v-show` 而不是 `v-if`**——选择器里已选的机器与 profile 状态不能在切到 catalog 时被销毁。

4. Tab 内容区用 `v-show` 挂载 catalog：

```html
      <DeployPipelinesTab v-show="tab === 'pipeline'" ... />
      <DeployServicesTab v-show="tab === 'services'" ... />
      <DeployModelsTab v-show="tab === 'models'" ... />
      <DeployParamsTab v-show="tab === 'params'" ... />
      <DeployCatalogTab v-show="tab === 'catalog'" :role="auth.role" />
```

**必须用 `v-show`**：Task 12 Step 1 的 `test_切走再切回_catalog_保留组件状态` 断言组件实例不重建，`v-if` 会销毁重建导致筛选与分页丢失。

5. `tab` ref 的类型与 query 同步（现有 watch）扩展为支持 `catalog`：

```ts
const tab = ref<'pipeline' | 'services' | 'models' | 'params' | 'catalog'>('pipeline')

watch(
  () => route.query.tab,
  (value) => {
    const next = String(value ?? '')
    if (['pipeline', 'services', 'models', 'params', 'catalog'].includes(next)) {
      tab.value = next as typeof tab.value
    }
  },
  { immediate: true },
)

watch(tab, (value) => {
  if (route.query.tab !== value) {
    router.replace({ query: { ...route.query, tab: value } })
  }
})
```

- [ ] **Step 4: 运行测试确认通过**

```bash
cd console/frontend
npx vitest run src/views/DeployView.tab.spec.ts
```

Expected: 6 passed

- [ ] **Step 5: 全量前端测试与类型检查**

```bash
cd console/frontend
npm run test:unit
npm run type-check
```

Expected: 全绿，无类型错误

- [ ] **Step 6: 提交**

```bash
git add console/frontend/src/views/DeployView.vue console/frontend/src/views/DeployView.tab.spec.ts
git commit -m "feat(fe): DeployView 集成第 5 个参数元数据 Tab"
```

---

## Task 13: 浏览器实测与多分辨率验证

**前置：后端与前端服务都要在跑。**

- [ ] **Step 1: 启动服务**

```bash
# 终端 1：后端
cd console/backend
$env:JWT_SECRET_KEY='catalog-schema-validator-placeholder-32b'
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 2：前端
cd console/frontend
npm run dev
```

Expected: `http://localhost:3000` 可访问

- [ ] **Step 2: 用 browser_use 跑全流程**

交给 `browser_use` 子代理，query 内容：

```
Open http://localhost:3000/console/deploy?tab=catalog.
Goal: 验证参数元数据 Tab 的全部功能与布局。
Previous progress: None.
Done when:
1. 5 个 Tab（管线/服务/模型/参数/参数元数据）全部可见，点击「参数元数据」后表格出现 228 条引擎参数的记录；
2. 切到「控制台配置」段后表格列含「环境变量」且不含「后端」；
3. 新增一条元数据、编辑它、软删除它、打开「显示已删除」后能恢复它，每步都有成功提示；
4. 在 1920x1080、1440x900、1024x768 三种分辨率下截图，表格无横向溢出、抽屉宽度正常、筛选栏换行不重叠。
Report PASS/FAIL/BLOCKED with evidence.
```

- [ ] **Step 3: 验证三级优先级现场生效**

在浏览器或 psql 里依次验证：

```sql
-- 观察 source：当前应为 db
SELECT config_key, value FROM cfg_config WHERE config_key = 'console.lb_mode';

-- 清空该行 → 应回退到 file（YAML default）
DELETE FROM cfg_config WHERE config_key = 'console.lb_mode';
```

然后刷新页面看「来源」标签从 `db` 变成 `file`。再临时把 YAML 里 `lb_mode` 的 `default` 删掉，应回退到 `env`。

验证完恢复现场：

```bash
cd console/backend
python scripts/generate_catalog_seed_sql.py --out ../docs/scene/parameter-catalog-seed.sql
psql 'postgresql://ai-user:admin123@localhost:5432/s2s_db' -f ../docs/scene/parameter-catalog-seed.sql
```

- [ ] **Step 4: 验证与 params Tab 无冲突**

在 params Tab 改一个值（不保存），切到 catalog Tab 再切回，确认草稿 patch 仍在。

- [ ] **Step 5: 记录测试结果**

把截图与结论追加到 `docs/superpowers/specs/2026-12-07-parameter-metadata-management-design.md` 末尾的「验证记录」小节。

- [ ] **Step 6: 提交**

```bash
git add docs/superpowers/specs/2026-12-07-parameter-metadata-management-design.md
git commit -m "docs: 记录参数元数据管理页面浏览器实测结果"
```

---

## 收尾检查清单

- [ ] `cd console/backend && python -m pytest tests/ -v` 全绿
- [ ] `cd console/backend && python scripts/validate_catalog_schema.py` 通过
- [ ] `cd console/frontend && npm run test:unit` 全绿
- [ ] `cd console/frontend && npm run type-check` 无错误
- [ ] `alembic current` 显示 `0047_refresh_comments_0046`
- [ ] 两张表的中文注释在 PostgreSQL 里可见
- [ ] 浏览器实测 PASS（三种分辨率）
