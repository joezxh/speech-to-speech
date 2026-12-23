import io

APPEND = '''

def test_params_channel_forwards_catalog_keys_and_rejects_unknown(client, monkeypatch):
    """params 通道：catalog hot 键下发；白名单外键 400 拒绝（命令不出栈）。"""
    recorder = _CommandRecorder(
        report={"ok": True, "result": {"updated": ["blocks.vad.settings.thresh"], "failed": []}}
    )
    recorder.install(monkeypatch)
    headers = _auth(client)

    refused = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "params": {"runtime.server.port": 8765}},
        headers=headers,
    )
    assert refused.status_code == 400
    assert refused.json()["code"] == "unsupported_field"
    assert refused.json()["detail"] == [{"field": "runtime.server.port"}]
    assert recorder.calls == []

    accepted = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "params": {"blocks.vad.settings.thresh": 0.7}},
        headers=headers,
    )
    assert accepted.status_code == 200
    data = accepted.json()["data"]
    assert data["updated"] == ["blocks.vad.settings.thresh"]
    call = recorder.calls[0]
    assert call["kind"] == "sessions_update"
    assert call["payload"]["params"] == {"blocks.vad.settings.thresh": 0.7}
    both = client.post(
        "/api/v1/sessions/update",
        json={
            "scope": "all",
            "session": {"instructions": "hi"},
            "params": {"blocks.vad.settings.thresh": 0.8},
        },
        headers=headers,
    )
    assert both.status_code == 200
    assert recorder.calls[1]["payload"]["session"] == {"instructions": "hi"}
    assert recorder.calls[1]["payload"]["params"] == {"blocks.vad.settings.thresh": 0.8}


def test_params_only_empty_session_patch_is_accepted(client, monkeypatch):
    """只传 params（session 为空 dict）不再报 empty patch。"""
    recorder = _CommandRecorder(report={"ok": True, "result": {"updated": [], "failed": []}})
    recorder.install(monkeypatch)
    response = client.post(
        "/api/v1/sessions/update",
        json={"scope": "all", "session": {}, "params": {"blocks.stt.settings.stt_language": "zh"}},
        headers=_auth(client),
    )
    assert response.status_code == 200
'''

path = r"console\backend\tests\integration\test_sessions_api.py"
text = io.open(path, encoding="utf-8").read()
if "test_params_channel_forwards_catalog_keys" not in text:
    text = text.rstrip("\n") + APPEND
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    print("appended")
else:
    print("already present")
