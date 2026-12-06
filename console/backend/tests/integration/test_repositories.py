from app.repositories.draft_repository import CfgDraftRepository


def test_draft_round_trip(db_session):
    repo = CfgDraftRepository(db_session)
    assert repo.get("prod") is None
    repo.put("prod", base_version=0, patch={"vad.min_silence_ms": 900}, actor="alice")
    row = repo.get("prod")
    assert row.patch == {"vad.min_silence_ms": 900} and row.base_version == 0
    assert repo.drop("prod") is True and repo.get("prod") is None
