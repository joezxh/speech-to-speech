#!/bin/bash
# ASR / LLM / TTS smoke test against the K8s pipeline (run after Pods are Ready).
# Run from 192.168.1.137 (admin kubeconfig) via kubectl port-forward, or from
# any machine with network access to the Higress VIP s2s.test (192.168.110.221).
set -u

BASE="${S2S_BASE_URL:-http://127.0.0.1:8765}"
echo "Using BASE=$BASE"

echo "===== WS /v1/realtime handshake (expect 101) ====="
curl -i -N --http1.1 -m 5 \
  -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' -H 'Sec-WebSocket-Version: 13' \
  "$BASE/v1/realtime" 2>&1 | head -12

echo "===== ASR /v1/audio/transcriptions ====="
# Requires a 16k mono wav file. Set WAV=/path/to/test.wav.
if [ -f "${WAV:-/nonexistent}" ]; then
  curl -s -m 60 -X POST "$BASE/v1/audio/transcriptions" \
    -F "file=@$WAV" -F "model=FireRedASR2-AED" -F "language=zh" | head -c 500; echo
else
  echo "WAV not set; skipping ASR smoke. Generate one with: ffmpeg -f lavfi -i sine=frequency=440:duration=2 -ar 16000 -ac 1 test.wav"
fi

echo "===== TTS /v1/audio/speech ====="
curl -s -m 120 -o /tmp/s2s-tts.wav -w 'TTS HTTP=%{http_code} bytes=%{size_download}\n' \
  -X POST "$BASE/v1/audio/speech" \
  -H 'Content-Type: application/json' \
  -d '{"model":"voxcpm2-2b","input":"你好，这是Kubernetes部署后的语音合成测试。","voice":"default"}'

echo "===== LLM chat-completions (via pipeline /v1/realtime is WS; use external LLM directly) ====="
curl -s -m 30 -H 'Authorization: Bearer eeb304754911e931fc85019ba8d4fae3fbb1a7f94cab659c' \
  -H 'Content-Type: application/json' \
  -X POST 'http://192.168.110.222:8080/v1/chat/completions' \
  -d '{"model":"qwen4-35b-a3b-ud-q8_k_xl","messages":[{"role":"user","content":"用一句话确认你在工作"}],"max_tokens":32}' | head -c 500; echo

echo "===== Embedded worker health (18081) ====="
kubectl -n speech-to-speech port-forward svc/s2s-pipeline 18081:18081 >/tmp/pf-18081.log 2>&1 &
PF_PID=$!
sleep 2
curl -s -m 5 http://127.0.0.1:18081/health | head -c 300; echo
kill $PF_PID 2>/dev/null || true
