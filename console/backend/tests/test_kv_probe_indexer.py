"""W6 KV_PROBE indexer：前缀定位、字段映射、字节游标、轮转重置、坏行不致命。

与 tests/unit/test_turn_latency_indexer.py 同一组失败模式：把人类行也入库、
轮转后沿用旧 offset、一行坏 JSON 中断整批、以及游标重复入库。
"""

from __future__ import annotations

from app.repositories import ops_kv_probe_event_repository as repo
from app.services import ops_kv_probe_indexer as indexer


def _line(payload_json: str, *, prefix_ts: str | None = None) -> str:
    line = f"{indexer.PREFIX}{payload_json}"
    return f"{prefix_ts} {line}" if prefix_ts else line


def test_kv_probe_lines_are_ingested_with_field_mapping(tmp_path, db_session):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    full = (
        '{"session_id":"sess-1","turn_id":"turn-1","event_type":"probe",'
        '"source":"engine","version":1,"lcp_version":3,"lcp_kept":12,'
        '"lcp_tail":4,"n_reused":8,"n_decoded":2,"probe_ms":12.5,'
        '"decision":"W","confidence":0.91}'
    )
    prefixed = _line(full, prefix_ts="2026-12-20T10:11:12.123Z")
    bare = _line(
        '{"ts":"2026-12-20T11:00:00Z","session_id":"sess-2",'
        '"event_type":"hit","lcp_kept":3}'
    )
    (log_dir / indexer.TARGET).write_text(
        "boot line without marker\n" + prefixed + "\n" + bare + "\n",
        encoding="utf-8",
    )

    result = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert result["ingested"] == 2
    assert result["skipped"] == 0

    items, total = repo.list_events(db_session, page=1, page_size=50)
    assert total == 2
    by_session = {row.session_id: row for row in items}

    first = by_session["sess-1"]
    assert first.turn_id == "turn-1"
    assert first.event_type == "probe"
    assert first.source == "engine"
    assert first.version == 1
    assert first.lcp_version == 3
    assert first.lcp_kept == 12
    assert first.lcp_tail == 4
    assert first.n_reused == 8
    assert first.n_decoded == 2
    assert first.probe_ms == 12.5
    assert first.decision == "W"
    assert first.confidence == 0.91
    # 完整原始事件保留在 payload。
    assert first.payload["session_id"] == "sess-1"
    assert first.payload["decision"] == "W"
    # payload 未带 ts 时使用行首日志时间戳。
    assert (first.ts.year, first.ts.month, first.ts.day) == (2026, 12, 20)
    assert (first.ts.hour, first.ts.minute, first.ts.second) == (10, 11, 12)

    second = by_session["sess-2"]
    assert second.event_type == "hit"
    assert second.lcp_kept == 3
    assert second.turn_id is None
    assert second.probe_ms is None
    # payload 内 ISO ts 优先于文件 mtime 兜底。
    assert (second.ts.hour, second.ts.minute) == (11, 0)


def test_real_engine_nested_lcp_shape_is_flattened(tmp_path, db_session):
    """W3 kv_probe_manager._emit_event 的真实 JSON：lcp 嵌套块 + probabilities。"""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    engine_event = (
        '{"version":1,"type":"kv_probe","event_type":"final_probe",'
        '"session_id":"sess-real","turn_id":"turn-9","turn_revision":2,'
        '"ts":1766239872.5,"lcp":{"lcp":4,"kept_tokens":4,"tail_tokens":2,'
        '"fully_hit":false,"mode":"token","prefix_id":"p-1","version":7,'
        '"n_reused":11,"n_decoded":6},"probe_ms":8.25,'
        '"decision":"B","probabilities":{"W":0.05,"B":0.93,"S":0.01,"I":0.01},'
        '"bridge":{"status":"ok"}}'
    )
    # 生产日志行通常带 logging formatter 的时间戳/级别前缀。
    (log_dir / indexer.TARGET).write_text(
        "2026-12-20 10:11:12,123 INFO speech_to_speech.pipeline.kv_probe: "
        + indexer.PREFIX
        + engine_event
        + "\n",
        encoding="utf-8",
    )

    result = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert result["ingested"] == 1
    items, _ = repo.list_events(db_session, page=1, page_size=10)
    row = items[0]
    assert row.event_type == "final_probe"
    assert row.session_id == "sess-real"
    assert row.turn_id == "turn-9"
    assert row.lcp_version == 7
    assert row.lcp_kept == 4
    assert row.lcp_tail == 2
    assert row.n_reused == 11
    assert row.n_decoded == 6
    assert row.probe_ms == 8.25
    assert row.decision == "B"
    # confidence 从 probabilities[decision] 扁平化。
    assert row.confidence == 0.93
    # epoch 秒被解析为 UTC 事件时间（1766239872 == 2025-12-20T... 仅校验日期不回退）。
    assert row.ts.year >= 2025
    assert row.payload["bridge"]["status"] == "ok"


def test_a_broken_line_is_skipped_without_losing_the_batch(tmp_path, db_session):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    lines = [
        _line('{"session_id":"s1","event_type":"probe"}'),
        _line("{not valid json"),
        # 标记前允许有人类日志前缀（时间戳/级别等）。
        "2026-12-20 INFO engine " + _line('{"session_id":"s2","event_type":"hit"}'),
    ]
    (log_dir / indexer.TARGET).write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert result["skipped"] == 1
    assert result["ingested"] == 2
    items, total = repo.list_events(db_session, page=1, page_size=50)
    assert total == 2
    assert sorted(row.session_id for row in items) == ["s1", "s2"]


def test_a_rotated_file_is_read_from_the_start(tmp_path, db_session):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    target = log_dir / indexer.TARGET
    target.write_text(_line('{"session_id":"s1","event_type":"probe"}') + "\n", encoding="utf-8")
    first = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert first["ingested"] == 1

    target.unlink()
    target.write_text(_line('{"session_id":"s2","event_type":"probe"}') + "\n", encoding="utf-8")
    second = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert second["reset"] is True
    assert second["ingested"] == 1
    _, total = repo.list_events(db_session, page=1, page_size=50)
    assert total == 2


def test_a_second_tick_reads_only_new_bytes(tmp_path, db_session):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    target = log_dir / indexer.TARGET
    target.write_text(_line('{"session_id":"s1","event_type":"probe"}') + "\n", encoding="utf-8")
    first = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert first["ingested"] == 1
    assert first["reset"] is False

    with target.open("a", encoding="utf-8") as handle:
        handle.write(_line('{"session_id":"s2","event_type":"hit"}') + "\n")

    second = indexer.ingest_once(db_session, log_dir=log_dir, data_dir=tmp_path)
    assert second["reset"] is False
    assert second["ingested"] == 1
    _, total = repo.list_events(db_session, page=1, page_size=50)
    assert total == 2


def test_missing_log_is_reported_not_raised(tmp_path, db_session):
    result = indexer.ingest_once(
        db_session, log_dir=tmp_path / "no-logs-here", data_dir=tmp_path
    )
    assert result["missing"] is True
    assert result["ingested"] == 0
    assert result["skipped"] == 0
