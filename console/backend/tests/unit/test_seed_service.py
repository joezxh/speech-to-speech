"""三类种子首启播种：幂等、表非空跳过、结构告警不阻断（TDD RED → GREEN）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models.model_registry import ParamModelBackend, ParamModelCard
from app.models.param_audit import ParamAudit
from app.models.template import ParamTemplate
from app.services.seed_service import apply_seeds

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REAL_SEED_DIR = BACKEND_ROOT / "app" / "seed_data"


def _write_seeds(root: Path, *, duplicate_card: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    cards = [
        {
            "id": "demo-asr",
            "name": "Demo ASR",
            "kind": "stt",
            "version": "1",
            "provider": "demo",
            "repoId": "demo/asr",
            "weightFormat": "safetensors",
            "backendName": "stt.demo",
            "defaultLoadParams": {},
            "minVramGb": 1.0,
            "license": "Apache-2.0",
            "status": "available",
            "notes": "",
        }
    ]
    if duplicate_card:
        cards.append(dict(cards[0]))
    payload = {
        "generatedAt": "2026-11-29T00:00:00Z",
        "pipelineVersion": "test",
        "cards": cards,
        "backends": [
            {
                "backendKey": "stt.demo",
                "name": "demo",
                "kind": "stt",
                "configPrefix": "demo",
                "vramMb": 1024,
                "capabilities": {},
                "requiredExtra": None,
                "paramSchema": {"demo.model": {"type": "string", "default": "demo"}},
            }
        ],
    }
    (root / "model_cards.json").write_text(json.dumps(payload), encoding="utf-8")
    (root / "param_schemas.json").write_text(
        json.dumps({"stt.demo": payload["backends"][0]["paramSchema"]}), encoding="utf-8"
    )
    (root / "config_templates.json").write_text(
        json.dumps(
            {
                "seedVersion": "test",
                "templates": [
                    {
                        "name": "默认运行模板",
                        "effect": "runtime",
                        "platform": "gpu",
                        "status": "draft",
                        "scene": "",
                        "minVramGb": None,
                        "fields": [
                            {
                                "key": "init_chat_prompt",
                                "value": "",
                                "patch": "init_chat_prompt",
                                "source": "builtin_seed",
                                "hot": True,
                            }
                        ],
                        "description": "种子模板",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return root


@pytest.fixture
def seed_dir(tmp_path) -> Path:
    return _write_seeds(tmp_path / "seeds")


def test_apply_seeds_populates_empty_tables_once(db_session, seed_dir):
    summary = apply_seeds(db_session, seed_dir)

    cards = db_session.scalars(select(ParamModelCard)).all()
    backends = db_session.scalars(select(ParamModelBackend)).all()
    templates = db_session.scalars(select(ParamTemplate)).all()
    assert summary["cards"] == 1
    assert len(cards) == 1 and len(backends) == 1 and len(templates) == 1
    assert cards[0].source == "builtin_seed"
    assert cards[0].synced_at is None
    assert backends[0].backend_name == "stt.demo"
    assert db_session.scalar(
        select(ParamAudit).where(ParamAudit.action == "seed.apply")
    ).result == "ok"

    again = apply_seeds(db_session, seed_dir)
    assert again["cards"] == 0
    assert len(db_session.scalars(select(ParamModelCard)).all()) == 1


def test_apply_seeds_skips_only_nonempty_tables(db_session, seed_dir):
    existing = ParamModelCard(
        model_id="manual", name="Manual", kind="llm", version="1",
        provider="manual", weight_format="remote", backend_name="llm.manual",
        status="available", source="manual",
    )
    db_session.add(existing)
    db_session.commit()

    apply_seeds(db_session, seed_dir)

    cards = {row.model_id for row in db_session.scalars(select(ParamModelCard)).all()}
    assert cards == {"manual"}
    assert db_session.scalars(select(ParamModelBackend)).all()
    assert db_session.scalars(select(ParamTemplate)).all()


def test_malformed_seed_warns_and_keeps_valid_rows(db_session, tmp_path):
    bad_dir = _write_seeds(tmp_path / "bad", duplicate_card=True)

    summary = apply_seeds(db_session, bad_dir)

    assert summary["alerts"]
    assert len(db_session.scalars(select(ParamModelCard)).all()) == 1
    assert db_session.scalar(
        select(ParamAudit).where(ParamAudit.action == "seed.apply")
    ).result == "warn"


def test_real_seed_files_cover_models_schemas_and_templates():
    export = json.loads((REAL_SEED_DIR / "model_cards.json").read_text(encoding="utf-8"))
    schemas = json.loads((REAL_SEED_DIR / "param_schemas.json").read_text(encoding="utf-8"))
    templates = json.loads((REAL_SEED_DIR / "config_templates.json").read_text(encoding="utf-8"))

    assert len(export["cards"]) >= 17
    assert len(export["backends"]) >= 10
    assert set(schemas) == {item["backendKey"] for item in export["backends"]}
    assert len(templates["templates"]) == 2
