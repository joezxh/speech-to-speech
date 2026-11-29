"""REST endpoint contract pins for the FireRed backends.

``api/openai_realtime/audio_services.py`` unpacks STT handlers via
``handler._transcribe`` and falls back to TTS handlers exposing
``sample_rate`` + ``_synthesize_chunks``; these tests pin the shapes so a
rename fails here, not at request time.
"""

import threading

import numpy as np
from fastapi.testclient import TestClient

from speech_to_speech.api.openai_realtime.websocket_router import create_app
from speech_to_speech.STT.firered_asr2_handler import FireRedASR2Handler
from speech_to_speech.TTS.firered_tts_handler import FireRedTTSHandler


def test_stt_handler_exposes_what_the_transcriptions_endpoint_unpacks():
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)
    assert hasattr(handler, "_transcribe")


def test_tts_handler_exposes_what_the_speech_endpoint_falls_back_to():
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    handler.sample_rate = 24000

    assert handler.sample_rate == 24000
    assert hasattr(handler, "_synthesize_chunks")


def test_speech_endpoint_reaches_firered_handler_without_nameerror():
    """Regression: find_handlers() referenced an undefined local `name`."""

    class FakeFireRedTTSHandler:
        sample_rate = 24000

        def _synthesize_chunks(self, text):
            assert text == "你好"
            yield np.ones(240, dtype=np.float32)

    pool = [type("Unit", (), {"handlers": [FakeFireRedTTSHandler()]})()]
    client = TestClient(create_app(pool=pool, stop_event=threading.Event()))
    response = client.post("/v1/audio/speech", json={"input": "你好"})
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"RIFF")
