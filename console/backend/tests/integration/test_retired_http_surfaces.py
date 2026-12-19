"""Regression tests for retired console HTTP surfaces (2026-12 cleanup).

The backing `cfg_config` table and config store stay active; the HTTP face is
gone.  Probe and LB rule-write endpoints are likewise absent while the read
surface remains available.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.main import create_app


def test_config_http_routes_are_retired(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)

    for method, path in (("GET", "/api/v1/config"), ("GET", "/api/v1/config/schema")):
        response = client.request(method, path, follow_redirects=False)
        # GET falls through to the SPA catch-all; it no longer returns API JSON.
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
    response = client.put("/api/v1/config", json={"values": {}}, follow_redirects=False)
    assert response.status_code == 405


def test_probe_and_lb_write_routes_are_retired(db_session, monkeypatch, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setattr("app.main.console_settings.static_dir", str(dist))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    client = TestClient(app)

    assert client.post("/api/v1/instances/node-1/probe", follow_redirects=False).status_code == 405
    assert client.post("/api/v1/lb/rules", json={}, follow_redirects=False).status_code == 405
    assert client.put("/api/v1/lb/rules/1", json={}, follow_redirects=False).status_code == 405
    assert client.delete("/api/v1/lb/rules/1", follow_redirects=False).status_code == 405
