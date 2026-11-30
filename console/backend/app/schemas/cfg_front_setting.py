"""前台设置的读写模型（spec 2026-11-28 §后端 3）。

值的类型是 `Any`：服务端按字段目录的类型强转（与 `app/config/_schema.py` 的
`coerce()` 同一套取值域校验口径，但类型由字段目录决定而非 `ConfigItem`），
非法值 400 且整批不落库。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CfgFrontSettingsUpdate(BaseModel):
    """`values` 是部分 upsert；值为 `null` 表示回落默认（删行）。"""

    values: dict[str, Any] = Field(default_factory=dict)
