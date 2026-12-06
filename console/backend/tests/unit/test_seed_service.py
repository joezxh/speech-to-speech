"""三类种子首启播种：幂等、表非空跳过、结构告警不阻断（TDD RED → GREEN）。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.models.bas_cluster import BasCluster
from app.models.bas_machine import BasMachine
from app.models.mdl_registry import MdlBackend, MdlCard
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.ops_audit import OpsAudit
from app.models.cfg_template import CfgTemplate
from app.models.pipe_binding import PipePipelineModel, PipePipelineService
from app.models.pipe_draft import PipeDraft
from app.models.pipe_pipeline import PipePipeline
from app.services.seed_service import SOURCE, apply_seeds, sync_model_cards_from_seed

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

    cards = db_session.scalars(select(MdlCard)).all()
    backends = db_session.scalars(select(MdlBackend)).all()
    templates = db_session.scalars(select(CfgTemplate)).all()
    assert summary["cards"] == 1
    assert len(cards) == 1 and len(backends) == 1 and len(templates) == 1
    assert cards[0].source == "builtin_seed"
    assert cards[0].synced_at is None
    assert backends[0].backend_name == "stt.demo"
    assert db_session.scalar(
        select(OpsAudit).where(OpsAudit.action == "seed.apply")
    ).result == "ok"

    again = apply_seeds(db_session, seed_dir)
    assert again["cards"] == 0
    assert len(db_session.scalars(select(MdlCard)).all()) == 1


def test_apply_seeds_skips_only_nonempty_tables(db_session, seed_dir):
    existing = MdlCard(
        model_id="manual", name="Manual", kind="llm", version="1",
        provider_id="self", weight_format="remote", backend_name="llm.manual",
        status="available", source="manual",
    )
    db_session.add(existing)
    db_session.commit()

    apply_seeds(db_session, seed_dir)

    cards = {row.model_id for row in db_session.scalars(select(MdlCard)).all()}
    assert cards == {"manual"}
    assert db_session.scalars(select(MdlBackend)).all()
    assert db_session.scalars(select(CfgTemplate)).all()


def test_malformed_seed_warns_and_keeps_valid_rows(db_session, tmp_path):
    bad_dir = _write_seeds(tmp_path / "bad", duplicate_card=True)

    summary = apply_seeds(db_session, bad_dir)

    assert summary["alerts"]
    assert len(db_session.scalars(select(MdlCard)).all()) == 1
    assert db_session.scalar(
        select(OpsAudit).where(OpsAudit.action == "seed.apply")
    ).result == "warn"


def test_real_seed_files_cover_models_schemas_and_templates():
    export = json.loads((REAL_SEED_DIR / "model_cards.json").read_text(encoding="utf-8"))
    schemas = json.loads((REAL_SEED_DIR / "param_schemas.json").read_text(encoding="utf-8"))
    templates = json.loads((REAL_SEED_DIR / "config_templates.json").read_text(encoding="utf-8"))

    assert len(export["cards"]) >= 17
    assert len(export["backends"]) >= 10
    assert set(schemas) == {item["backendKey"] for item in export["backends"]}
    assert len(templates["templates"]) == 2


def _write_service_and_draft_seeds(root: Path) -> None:
    (root / "services.json").write_text(
        json.dumps(
            {
                "machineId": "pipeline-1",
                "components": [
                    {
                        "serviceId": "component.stt.demo",
                        "kind": "stt",
                        "engine": "demo",
                        "port": 8765,
                        "endpoint": "http://127.0.0.1:8765",
                        "modelCardId": "demo-asr",
                        "regInfo": {"group": "component"},
                    },
                    {
                        "serviceId": "component.vad.demo",
                        "kind": "vad",
                        "engine": "demo-vad",
                        "port": 8765,
                        "endpoint": "http://127.0.0.1:8765",
                        "modelCardId": None,
                        "regInfo": {},
                    },
                ],
                "endpoints": [
                    {
                        "serviceId": "endpoint.realtime.ws",
                        "kind": "endpoint",
                        "engine": "realtime",
                        "port": 8765,
                        "endpoint": "http://127.0.0.1:8765/v1/realtime",
                        "modelCardId": None,
                        "regInfo": {"method": "WS"},
                    }
                ],
                "deployments": [
                    {
                        "serviceId": "component.stt.demo",
                        "modelCardId": "demo-asr",
                        "startupParams": {"device": "cuda"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (root / "pipeline_draft.json").write_text(
        json.dumps(
            {
                "profiles": [
                    {
                        "profile": "prod",
                        "baseVersion": 0,
                        "document": {
                            "schema_version": 2,
                            "models": {},
                            "blocks": {"vad": {"kind": "vad", "backend": "demo"}},
                            "nodes": {},
                            "runtime": {"server": {"host": "0.0.0.0", "port": 8765}},
                            "pipelines": {
                                "prod": {
                                    "stages": {"vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"},
                                    "num_pipelines": 1,
                                    "options": {},
                                }
                            },
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def _add_demo_machine(db_session) -> None:
    db_session.add(BasCluster(name="default"))
    db_session.flush()
    db_session.add(
        BasMachine(
            machine_id="pipeline-1", cluster_id="default",
            addr="http://127.0.0.1:8765", state="ok",
        )
    )
    db_session.commit()


def test_services_and_draft_are_seeded_idempotently(db_session, seed_dir):
    _add_demo_machine(db_session)
    _write_service_and_draft_seeds(seed_dir)

    summary = apply_seeds(db_session, seed_dir)

    assert summary["services"] == 3
    assert summary["deployments"] == 1
    assert summary["drafts"] == 1
    services = {row.service_id: row for row in db_session.scalars(select(MdlService)).all()}
    assert set(services) == {"component.stt.demo", "component.vad.demo", "endpoint.realtime.ws"}
    assert services["component.stt.demo"].machine_id == "pipeline-1"
    assert services["component.stt.demo"].model_card_id == "demo-asr"
    assert services["endpoint.realtime.ws"].reg_info["method"] == "WS"
    deployment = db_session.scalar(select(MdlDeployment))
    assert (deployment.machine_id, deployment.model_card_id, deployment.service_id) == (
        "pipeline-1", "demo-asr", "component.stt.demo"
    )
    assert deployment.startup_params == {"device": "cuda"}

    draft = db_session.scalar(select(PipeDraft))
    assert draft is not None
    assert draft.profile == "prod"
    assert draft.schema_version == 2
    assert draft.document["schema_version"] == 2
    assert "prod" in draft.document["pipelines"]
    assert draft.patch == {}

    again = apply_seeds(db_session, seed_dir)
    assert again["services"] == 0 and again["deployments"] == 0 and again["drafts"] == 0
    assert len(db_session.scalars(select(MdlService)).all()) == 3
    assert len(db_session.scalars(select(PipeDraft)).all()) == 1


def test_service_seed_skips_when_machine_missing(db_session, seed_dir):
    _write_service_and_draft_seeds(seed_dir)

    summary = apply_seeds(db_session, seed_dir)

    assert summary["services"] == 0
    assert summary["deployments"] == 0
    assert "service:unknown_machine:pipeline-1" in summary["alerts"]
    assert db_session.scalars(select(MdlService)).all() == []


def test_service_seed_skips_unknown_model_card(db_session, seed_dir):
    _add_demo_machine(db_session)
    _write_service_and_draft_seeds(seed_dir)
    # Add a service whose modelCardId is absent from mdl_card.
    payload = json.loads((seed_dir / "services.json").read_text(encoding="utf-8"))
    payload["components"][0]["modelCardId"] = "nonexistent-card"
    (seed_dir / "services.json").write_text(json.dumps(payload), encoding="utf-8")

    summary = apply_seeds(db_session, seed_dir)

    assert summary["services"] == 3  # bad FK nulled but row kept, not skipped
    assert any("service:unknown_card:nonexistent-card" in a for a in summary["alerts"])
    svc = db_session.scalar(
        select(MdlService).where(MdlService.service_id == "component.stt.demo")
    )
    assert svc.model_card_id is None  # bad FK nulled, row kept


def test_real_service_and_draft_seed_files_are_complete():
    services = json.loads((REAL_SEED_DIR / "services.json").read_text(encoding="utf-8"))
    draft = json.loads((REAL_SEED_DIR / "pipeline_draft.json").read_text(encoding="utf-8"))

    assert services["machineId"] == "pipeline-1"
    assert len(services["components"]) >= 5
    assert len(services["endpoints"]) >= 20
    ids = [row["serviceId"] for row in services["components"] + services["endpoints"]]
    assert len(ids) == len(set(ids))
    assert all(row["serviceId"] in ids for row in services["deployments"])
    endpoints = {row["endpoint"] for row in services["endpoints"]}
    for path in (
        "/v1/realtime", "/v1/audio/transcriptions", "/v1/audio/speech",
        "/v1/audio/embeddings", "/v1/audio/emotion",
    ):
        assert any(path in ep for ep in endpoints)

    profiles = draft["profiles"]
    assert profiles and profiles[0]["profile"] == "prod"
    doc = profiles[0]["document"]
    assert doc["schema_version"] == 2
    assert set(doc["nodes"]) >= {"visemes", "diarization"}
    assert doc["pipelines"]["prod"]["stages"] == {
        "vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"
    }
    assert doc["runtime"]["server"]["port"] == 8765


def test_real_pipeline_template_seed_file_is_complete():
    payload = json.loads((REAL_SEED_DIR / "pipeline_templates.json").read_text(encoding="utf-8"))
    cards = json.loads((REAL_SEED_DIR / "model_cards.json").read_text(encoding="utf-8"))
    services = json.loads((REAL_SEED_DIR / "services.json").read_text(encoding="utf-8"))
    card_ids = {c["id"] for c in cards["cards"]}
    service_ids = {s["serviceId"] for s in services["components"] + services["endpoints"]}

    templates = payload["templates"]
    assert len(templates) == 3
    assert {t["scene"] for t in templates} == {"meeting", "edge", "visual"}
    for t in templates:
        doc = t["document"]
        assert doc["schema_version"] == 2
        assert set(doc["blocks"]) == {"vad", "stt", "llm", "tts"}
        assert set(doc["pipelines"]) and doc["runtime"]["server"]["port"] == 8765
        assert all(mid in card_ids for mid in t["models"].values())
        assert all(s["serviceId"] in service_ids for s in t["services"])


def test_pipeline_templates_seeded_with_bindings_idempotently(db_session):
    _add_demo_machine(db_session)

    summary = apply_seeds(db_session, REAL_SEED_DIR)

    assert summary["pipelineTemplates"] == 3
    rows = db_session.scalars(
        select(PipePipeline).where(PipePipeline.is_template.is_(True))
    ).all()
    assert len(rows) == 3
    meeting = next(r for r in rows if r.name == "Meeting baseline v2")
    assert meeting.scene == "meeting" and meeting.schema_version == 2
    bindings = {
        b.block_id: b
        for b in db_session.scalars(
            select(PipePipelineModel).where(PipePipelineModel.pipeline_id == meeting.id)
        )
    }
    assert set(bindings) == {"vad", "stt", "llm", "tts"}
    assert bindings["stt"].model_id == "sensevoice-small"
    assert bindings["vad"].model_id is None  # firered 无卡片
    assert bindings["stt"].recommended["sense_voice_stt_language"] == "zh"
    svc_bindings = {
        s.target: s
        for s in db_session.scalars(
            select(PipePipelineService).where(PipePipelineService.pipeline_id == meeting.id)
        )
    }
    assert svc_bindings["@process"].service_id == "endpoint.realtime.ws"
    assert svc_bindings["@process"].params["log_level"] == "debug"
    assert svc_bindings["diarization"].service_id == "component.voiceprint.qwen3-speaker"

    again = apply_seeds(db_session, REAL_SEED_DIR)
    assert again["pipelineTemplates"] == 0
    assert len(
        db_session.scalars(select(PipePipeline).where(PipePipeline.is_template.is_(True))).all()
    ) == 3


def test_sync_model_cards_adds_new_updates_status_and_is_idempotent(db_session, tmp_path):
    seed_dir = _write_seeds(tmp_path / "seeds")  # creates stt.demo backend/card set
    apply_seeds(db_session, seed_dir)  # seed initial cards (source=builtin_seed)

    # Build a sync dir with stt.demo backend + a new parakeet backend.
    sync_dir = tmp_path / "sync"
    sync_dir.mkdir()
    payload = {
        "backends": [
            {"backendKey": "stt.demo", "kind": "stt", "configPrefix": "demo", "capabilities": {}, "paramSchema": {}},
            {"backendKey": "stt.parakeet-tdt", "kind": "stt", "configPrefix": "parakeet_tdt",
             "capabilities": {}, "paramSchema": {}},
        ],
        "cards": [
            {"id": "demo-asr", "name": "Demo ASR", "kind": "stt", "version": "1",
             "provider": "demo", "backendName": "stt.demo", "weightFormat": "safetensors",
             "status": "deprecated", "notes": "marked not enabled"},
            {"id": "parakeet-tdt-0.6b-v3", "name": "Parakeet", "kind": "stt", "version": "0.6b-v3",
             "provider": "NVIDIA", "repoId": "nvidia/parakeet-tdt-0.6b-v3",
             "backendName": "parakeet-tdt", "weightFormat": "torch-archive", "status": "available",
             "notes": "new card"},
        ],
    }
    (sync_dir / "model_cards.json").write_text(json.dumps(payload), encoding="utf-8")
    db_session.add(MdlBackend(backend_name="stt.parakeet-tdt", kind="stt", config_prefix="parakeet_tdt"))
    db_session.commit()

    result = sync_model_cards_from_seed(db_session, sync_dir)

    assert result["added"] == ["parakeet-tdt-0.6b-v3"]
    assert "demo-asr" in result["updated"]
    cards = {c.model_id: c for c in db_session.scalars(select(MdlCard)).all()}
    assert cards["demo-asr"].status == "deprecated"  # status updated from seed
    assert cards["parakeet-tdt-0.6b-v3"].backend_name == "stt.parakeet-tdt"

    # Idempotent: no new adds, backend already-known.
    again = sync_model_cards_from_seed(db_session, sync_dir)
    assert again["added"] == []
    assert len(db_session.scalars(select(MdlCard)).all()) == 2


def test_card_sync_never_touches_agent_sourced_cards(db_session, tmp_path):
    seed_dir = _write_seeds(tmp_path / "seeds")
    apply_seeds(db_session, seed_dir)
    # Mark demo-asr as agent-sourced with a managed note.
    card = db_session.scalar(select(MdlCard).where(MdlCard.model_id == "demo-asr"))
    card.source = "agent:machine-1"
    card.managed_notes = "operator override"
    db_session.commit()

    sync_model_cards_from_seed(db_session, tmp_path / "seeds", only_source=SOURCE)

    card = db_session.scalar(select(MdlCard).where(MdlCard.model_id == "demo-asr"))
    assert card.managed_notes == "operator override"
    assert card.source == "agent:machine-1"  # untouched