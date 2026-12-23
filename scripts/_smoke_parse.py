"""零参冒烟：默认参数解析两层验证（不起真实模型）。

1) dataclass 引擎字段名带 stage 前缀（stt_model_name / tts_model_name / llm 裸名）
2) normalize 后 handler kwargs 为裸名（device/model_name/language/...）——handler 契约零变更
"""
import sys
from dataclasses import fields

sys.path.insert(0, "src")

from speech_to_speech.s2s_pipeline import parse_arguments  # noqa: E402

args = parse_arguments([], command="serve")


def spec_fields(spec):
    return {f.name for f in fields(spec.config_type)}


stt = args.stt_backend
print(f"STT default backend: {stt.name}")
stt_fields = spec_fields(stt.spec)
assert "stt_model_name" in stt_fields and "stt_device" in stt_fields, stt_fields
assert "sense_voice_stt_model_name" not in str(stt_fields)
assert {"model_name", "device", "language"} <= set(stt.config), stt.config
assert not any(k.startswith("stt_") for k in stt.config), stt.config

tts = args.tts_backend
print(f"TTS default backend: {tts.name}")
tts_fields = spec_fields(tts.spec)
assert "tts_model_name" in tts_fields, tts_fields
assert not any(k.startswith("tts_") and k != "tts_instruction" for k in tts.config), tts.config
assert "model_name" in tts.config, tts.config

llm = args.llm_backend
print(f"LLM default backend: {llm.name}")
llm_fields = spec_fields(llm.spec)
assert "model_name" in llm_fields, llm_fields
assert "responses_api_stream" not in str(llm_fields)
if llm.name in ("responses-api", "chat-completions"):
    assert {"model_name", "base_url", "api_key", "stream", "reasoning_effort"} <= set(llm.config), llm.config

# responses-api dataclass（LLM 裸名字段，Q4 通用化）
from speech_to_speech.arguments_classes.responses_api_language_model_arguments import (
    ResponsesApiLanguageModelHandlerArguments,
)  # noqa: E402

ra_fields = {f.name for f in fields(ResponsesApiLanguageModelHandlerArguments)}
assert {"model_name", "base_url", "api_key", "stream", "reasoning_effort", "disable_thinking"} <= ra_fields, ra_fields

print("SMOKE OK: engine fields renamed, handler kwargs unchanged")
