#!/bin/bash
# Create the s2s-secrets Secret in namespace speech-to-speech.
# Run from a machine with admin kubeconfig (e.g. 192.168.1.137 as jiangwei).
# Credentials are passed as literals; they never enter Git.
#
# NOTE: JWT_SECRET_KEY / S2S_ADMIN_TOKEN / VOICEPRINT_API_KEY / LIVEKIT_* are
# placeholders here — replace them with real values before running, or keep the
# bundled defaults only for a non-production smoke test.
set -euo pipefail

kubectl -n speech-to-speech create secret generic s2s-secrets \
  --from-literal=DATABASE_URL='postgresql+psycopg2://postgres:postgres%402026%21@192.168.110.225:5432/s2s_db_v1' \
  --from-literal=GPUSTACK_API_KEY='eeb304754911e931fc85019ba8d4fae3fbb1a7f94cab659c' \
  --from-literal=JWT_SECRET_KEY='change-me-before-production' \
  --from-literal=S2S_ADMIN_TOKEN='change-me-before-production' \
  --from-literal=LIVEKIT_URL='ws://192.168.110.169:7880' \
  --from-literal=LIVEKIT_API_KEY='devkey' \
  --from-literal=LIVEKIT_API_SECRET='secret' \
  --from-literal=VOICEPRINT_API_KEY='vp_local_dev_key_change_me' \
  --dry-run=client -o yaml | kubectl apply -f -

echo "s2s-secrets created/updated in namespace speech-to-speech"
