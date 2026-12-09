#!/bin/bash
# Post-deployment verification for speech-to-speech on K8s (run after user manually starts Pods).
# Run from 192.168.1.137 (admin kubeconfig) or any machine with cluster admin access.
set -u

echo "===== 1. ArgoCD Application ====="
kubectl -n argocd get applications.argoproj.io speech-to-speech -o wide
kubectl -n argocd get applications.argoproj.io speech-to-speech -o jsonpath='{.status.sync.status}{" "}{.status.health.status}'; echo
kubectl -n argocd get applications.argoproj.io speech-to-speech -o jsonpath='{.status.conditions[0].message}'; echo

echo "===== 2. Pods / Deployments / Services ====="
kubectl -n speech-to-speech get pod,deploy,svc,ingress,pvc -o wide

echo "===== 3. GPU allocation on node-192-168-40-30 ====="
kubectl describe node node-192-168-40-30 | grep -A12 'Allocated resources'
kubectl -n speech-to-speech describe pod -l app=s2s-pipeline | grep -A8 -E 'Node:|nvidia.com/gpu' || true

echo "===== 4. Pipeline logs (model loading) ====="
kubectl -n speech-to-speech logs -l app=s2s-pipeline --tail=200 | grep -iE 'load|error|firered|voxcpm|livekit|ready|listen|8765' | tail -40

echo "===== 5. Console logs (DB connection) ====="
kubectl -n speech-to-speech logs -l app=s2s-console --tail=100 | grep -iE 'database|postgres|error|health|8000' | tail -30

echo "===== 6. Health endpoints (from inside cluster) ====="
kubectl -n speech-to-speech run curl-check --rm -it --image=curlimages/curl:8.5.0 --restart=Never -- sh -c '
  echo "pipeline /v1/pool:"; curl -s -m 5 http://s2s-pipeline:8765/v1/pool | head -c 300; echo
  echo "pipeline /v1/usage:"; curl -s -m 5 http://s2s-pipeline:8765/v1/usage | head -c 300; echo
  echo "console /api/v1/health:"; curl -s -m 5 http://s2s-console:8000/api/v1/health | head -c 300; echo
' 2>&1 || echo "curl-check failed"
