FROM node:24-slim AS agents-sdk

WORKDIR /sdk
COPY package.json package-lock.json .npmrc ./
RUN npm ci --omit=dev

# Single runtime container: serves the static front-end AND API proxies.
# HF Spaces (sdk: docker) routes traffic to $PORT, default 7860.
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=agents-sdk /sdk/node_modules/@openai/agents-realtime/dist/bundle/openai-realtime-agents.umd.js /app/vendor/openai-realtime-agents.umd.js
COPY --from=agents-sdk /sdk/node_modules/@ricky0123/vad-web/dist/bundle.min.js /sdk/node_modules/@ricky0123/vad-web/dist/bundle.min.js.LICENSE.txt /sdk/node_modules/@ricky0123/vad-web/dist/vad.worklet.bundle.min.js /sdk/node_modules/@ricky0123/vad-web/dist/silero_vad_v6.onnx /app/vendor/local-vad/
COPY --from=agents-sdk /sdk/node_modules/onnxruntime-web/dist/ort.wasm.min.js /sdk/node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs /sdk/node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm /app/vendor/local-vad/

# ── Deployment parameter console (console.html + /admin/*) ────────────────────
# 2026-12-17：参数目录的唯一来源是 console 数据库（meta_catalog_entry）。本 demo
# 控制台不再读盘上的 `parameter-catalog.yaml`，镜像里也就不再需要 COPY/挂载它：
# `/admin/catalog` 恒回 503 `catalog_unavailable` 并给出提示，版本 / 审计 / 实例
# 三个只读视图照常可用。参数面请用 `console/`。
#
# Everything else the console needs is a path or a token, all optional and all
# resolved at request time: PARAM_CONFIG_DIR (default ./config, one
# `<profile>.yaml` + optional `<profile>.env` per profile), PARAM_DB_PATH
# (SQLite: drafts / versions / audit), PARAM_COMPOSE_FILE + PARAM_COMPOSE_SERVICE
# (which container a publish recreates), PARAM_POOL_URL (the `/v1/pool` the
# publish flow probes), PARAM_VRAM_GB + PARAM_PIPELINE_VRAM_GB (the VRAM budget a
# render is validated against), ADMIN_TOKEN + OPERATOR_TOKEN (who may write),
# S2S_ADMIN_TOKEN (chain B forwarding to the pipeline's own admin route).

EXPOSE 7860

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "7860"]
