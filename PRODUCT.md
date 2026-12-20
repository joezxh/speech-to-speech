# Product

<!-- impeccable:product-schema 1 -->

> Headless initialization performed on 2026-12-20. The requested `/impeccable init` ran without an interactive interview, so the facts below are inferred from repository code, documentation, configuration, and durable project conventions. They should be corrected by the product owner when outdated or wrong.

## Platform

web

The Python engine, CLI, and GPU services are the runtime backend; the user-facing design surfaces are browser-based conversation and operations consoles. Robot, kiosk, and native-app integrations connect through the realtime protocol, audio, viseme, and callback interfaces rather than replacing the web platform designation.

## Users

- **Voice-agent end users** talk to the assistant through the browser demo, an OpenAI Realtime-compatible client, a robot, or another integrated application. They need low response latency, reliable interruption, clear conversation state, understandable errors, and accessible transcripts or status cues.
- **Implementation and operations engineers** deploy and troubleshoot the speech pipeline across local machines, Docker Compose, Kubernetes, GPU hosts, and multi-box environments. They need accurate health, machine/service/model state, logs, latency evidence, and safe configuration workflows.
- **Console administrators** manage machines, agents, services, models, deployment parameters, pipeline templates, voices, callbacks, audit records, and diagnostic probes. They need dense but scannable tables, forms, drawers, validation, auditability, and clear feedback for risky operations.
- **Developer integrators and open-source evaluators** self-host the modular pipeline, choose STT/VAD/LLM/TTS backends, use YAML/CLI configuration, and connect existing Realtime clients without adopting a hosted cloud service.

## Product Purpose

`speech-to-speech` is an open-source, modular, low-latency voice-agent system built from swappable open models. The core pipeline connects VAD, speech-to-text, a language model, and text-to-speech through streaming queues and exposes an OpenAI Realtime-compatible interface over WebSocket and WebRTC.

This workspace also contains a production-oriented operations console and Chinese deployment workflow: machine and agent management, model/service registries, deployment parameter metadata, profile and draft lifecycle, pipeline visualization and templates, voice library and precomputation, audit logs, callbacks, traffic/overview views, and KV-cache diagnostics.

Success means that an operator can deploy and observe a reliable real-time voice service, safely change configuration or models, trace what changed and why, and give end users a natural spoken conversation with acceptable latency and interruption behavior.

## Positioning

- **Self-hosted and model-flexible:** the default experience can run with local open models and no mandatory cloud API key; hosted or remote model endpoints remain optional.
- **Protocol-compatible:** clients built for the OpenAI Realtime API can point to the self-hosted server, with WebSocket as the primary path and WebRTC support where configured.
- **Stage-level modularity:** VAD, STT, LLM, TTS, voiceprint, emotion, diarization, and observability capabilities can be selected or extended without replacing the whole system.
- **Operations-aware distribution:** beyond the upstream engine and browser demo, this repository includes a Vue 3 + FastAPI console, agent synchronization, database-backed parameter metadata and profiles, pipeline orchestration UI, deployment manifests, and private-deployment documentation.
- **Production deployment focus:** documented targets include Windows/Linux development, Apple Silicon, NVIDIA CUDA hosts, Docker Compose, Kubernetes, MySQL/PostgreSQL/SQLite, supervisord, multi-instance proxying, and GPU-box architectures.

## Operating Context

- Engine users run `speech-to-speech local`, `talk`, or `serve`; configure behavior through CLI flags, YAML files, and environment variables; and inspect verbose logs or JSON protocol output when diagnosing issues.
- The browser demo is a voice-first surface served by its own Python/Node workflow, commonly on `http://localhost:7860`, and connects to the pipeline at `ws://127.0.0.1:8765/v1/realtime`.
- The operations console is a Vue 3 SPA with a FastAPI backend. Standalone development commonly uses Vite on port `3000` proxying `/api`, `/vendor`, and `/v1` to FastAPI on port `8000`; container deployments expose the console while the pipeline remains loopback-only on `8765`.
- `speech-to-speech serve --with-console` can host the FastAPI backend, built SPA, API routes, and pipeline realtime endpoint from one origin and process.
- Browser microphone access requires `localhost` or HTTPS; plain LAN HTTP origins cannot rely on `getUserMedia()`.
- The console shell contains two faces in one layout:
  - **Conversation face:** voice, history, tools, and settings.
  - **Operations face:** overview, traffic, machines, deploy, pipeline templates and editor, models, services, voices, audit, callbacks, and KV probe.
- The product is bilingual for Chinese operators and English/open-source users through `zh-CN` and `en-US` locale resources. Several deployment and operational documents are Chinese-first.
- Real deployments may include agent workers, LiveKit workers, voiceprint embedding services, speaker/audio endpoints, Redis/MySQL high-availability infrastructure, OpenELB/multi-segment networking, and external callback receivers.

## Capabilities and Constraints

### Runtime capabilities

- Streaming VAD → STT → LLM → TTS pipeline with thread/queue isolation and swappable backends.
- OpenAI Realtime GA event flow over WebSocket and supported WebRTC handshaking.
- Browser microphone capture, audio playback worklets, local interruption/VAD behavior, transcripts, tool-call display, reasoning/timing panels, camera/vision support in supported demo paths, and optional speech-to-viseme events.
- Optional voiceprint recognition, speech emotion recognition, diarization, LiveKit worker integration, KV probing, external callbacks, and agent control channels. These capabilities must remain compatible with the core Realtime, STT, LLM, TTS, and configuration paths.
- TTS output used by lip-sync/viseme processing is expected to converge on the established 16 kHz, 512-sample chunk contract.

### Console and operations capabilities

- JWT-protected console login and route guards; the conversation face is also behind the console login in the integrated shell.
- Machine registration, agent synchronization, service/model inventory, deployment status, and ok/partial/failed synchronization receipts.
- Database-backed parameter catalog and console metadata, profile base documents, drafts, versions, audits, validation, publish flow, and hot-update versus restart/model-reload actions.
- Pipeline visual editor, dry-run and validation modes, templates, model/service bindings, recommended parameters, and deployment parameter modal entry points.
- Voice library CRUD, preview, language/capability metadata, reference audio, built-in voices, and backend-specific precomputation where required.
- Audit history, callback configuration with environment-variable fallback, KV-cache event/stat/probability views, traffic and overview dashboards, and log/latency panels.
- The console can proxy realtime and audio endpoints in load-balancer mode; the browser should not learn internal pipeline ports or be used as an open proxy.

### Durable engineering constraints

- Preserve existing CLI commands/flags, YAML/environment configuration, Realtime protocol behavior, startup paths, deployment scripts, and callback environment fallback unless an explicit migration is provided.
- New STT/LLM/TTS/VAD/model capabilities should follow the existing backend registry, argument/schema metadata, configuration files, lazy import and degradation conventions, i18n/language declarations, tests, and documentation patterns.
- Voiceprint and emotion capabilities must not be broken by adding or switching TTS backends; voiceprint configuration remains independent where required.
- Optional agents, workers, probes, and integrations should default off or remain explicitly controlled so they do not add subscriptions, resource use, or startup coupling to the baseline path.
- Since 2026-12-17, the console parameter catalog, console metadata registry, and profile base documents are database-only at runtime. An empty database must fail closed until migrations and required seed/import steps are completed; `docs/scene/parameter-catalog.yaml` is seed material rather than a runtime source.
- Configuration changes must distinguish draft, actual, expected, and default values and make hot-reloadable versus restart-required effects explicit in the UI.
- Destructive cleanup, data deletion, history rewrite, force-push, remote publish, or production merge actions require explicit owner confirmation.
- Windows is an important development and private-deployment environment, but upstream CI coverage differs by platform; GPU/CUDA, ONNX, audio-device, and native-wheel behavior must be treated as environment-sensitive.

## Brand Commitments

- The project uses the upstream `speech-to-speech` name, Apache-2.0 license, repository identity, and `logo.png`; it should not imply an official hosted Hugging Face service where this workspace is a customized deployment/console distribution.
- The browser demo has an existing binding visual language in [demo/DESIGN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/DESIGN.md) and [demo/DESIGN-CN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/DESIGN-CN.md): a cool near-black monochrome canvas, saturated color reserved for the voice orb and small role echoes, Inter for UI prose, Geist Mono for machine/status text, hairline separation, restrained audio-reactive motion, and preserved brand-color exceptions for approved logos.
- The operations console has a separate dark visual reference in [console/design/console-preview.html](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/design/console-preview.html) and design tokens in `console/frontend/src/styles/`; it is implemented with Vue 3 and Ant Design Vue. Future console work should reuse existing tokens, shared components, and the `LabelledSelect` pattern rather than introducing a competing component system.
- Chinese and English copy should remain synchronized through the existing vue-i18n structure. UI labels should describe user actions and operational meaning, not expose raw internal implementation names without explanation.

## Evidence on Hand

- [README.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/README.md) and [README-CN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/README-CN.md): product positioning, quickstart, architecture, backends, CLI, Realtime API, and platform support.
- [AGENTS.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/AGENTS.md) and [AGENTS-CN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/AGENTS-CN.md): repository-specific engineering, evaluation, release, and safety rules.
- [demo/README.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/README.md), [demo/DESIGN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/DESIGN.md), [demo/index.html](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/index.html), and [demo/console.html](file:///d:/work/qwen-audio-agent/speech-to-speech-src/demo/console.html): browser conversation product, protocol behavior, timings, and demo visual system.
- [console/README.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/README.md): console architecture, process model, authentication, database bootstrap, proxying, and load balancing.
- [console/frontend/package.json](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/package.json): Vue 3, TypeScript, Vite, Pinia, Vue Router, Ant Design Vue, Vue Flow, i18n, testing, and browser SDK dependencies.
- [console/frontend/src/router/index.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/router/index.ts): authoritative route and navigation surface inventory.
- [console/design/console-preview.html](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/design/console-preview.html) and [console/design/console-refactor-demo.html](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/design/console-refactor-demo.html): operations console visual and interaction prototypes.
- [docs/configuration.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/configuration.md), [docs/deployment.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/deployment.md), [docs/console-service.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/console-service.md), and [docs/scene/console-scene.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/scene/console-scene.md): configuration, deployment, console services, and end-to-end test scenarios.
- [docs/scene/console-architecture-design.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/scene/console-architecture-design.md), [docs/scene/parameter-catalog.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/scene/parameter-catalog.md), and [docs/streaming-kv-probe-deployment-CN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/streaming-kv-probe-deployment-CN.md): architecture, parameter metadata, and KV probe operational context.
- Deployment artifacts under `deploy/`, `config/`, `Dockerfile*`, and `docker-compose*.yml` provide real packaging and environment constraints.
- No root `DESIGN.md` exists. The demo has a dedicated design document; the operations console has prototypes and implementation tokens but no single complete root-level design-system specification.

## Product Principles

1. **Compatibility first:** extend the engine, protocol, CLI, configuration, and console incrementally; do not break existing voice, voiceprint, emotion, callback, deployment, or model-backend workflows.
2. **Conversational latency and control:** optimize for fast first audio, accurate turn handling, visible streaming state, and reliable barge-in/interruption rather than decorative interface complexity.
3. **Operational truth:** show the actual machine, service, model, parameter, version, audit, and synchronization state; make drift, failure, and partial success explicit.
4. **Safe high-stakes changes:** separate local edits from applied, reloaded, restarted, published, and audited actions; validate before risky operations and preserve rollback/audit paths.
5. **Density with clarity:** the operations console is a professional tool. Use consistent navigation, labels, hierarchy, feedback, and accessible contrast so complex data remains scannable and reversible.

## Accessibility and Inclusion

- No formal accessibility certification or declared WCAG conformance level was found in repository evidence. The inferred design bar for new or changed web UI is WCAG 2.2 Level AA, including keyboard access, visible focus, semantic labels, sufficient contrast in both themes, reduced-motion support, and screen-reader-friendly state announcements.
- Existing project conventions already call for explicit field labels, unified select components, readable dropdown backgrounds and text in dark themes, and consistent 28 px control geometry in dense parameter views.
- Voice state must not be communicated by color alone: pair orb color with text, icon, transcript, or ARIA state.
- Real-time conversation should remain usable in noisy environments, for users without microphones or speakers, and for users who rely on transcripts, captions, visual status, or assistive technology.
- Chinese and English copy should both be treated as first-class; avoid embedding untranslated operator-facing strings in components.

## Open Decisions

- The next Impeccable target surface is unspecified: the voice conversation demo, the operations console, a specific console route/modal, documentation, or another web surface. Future design work should name the exact route, component, or HTML file.
- This root `PRODUCT.md` intentionally covers the full repository. If design work becomes concentrated in one child application, a child-specific `PRODUCT.md` under `demo/` or `console/frontend/` may later capture narrower user and workflow truth.
- The operations console's authoritative visual system still needs to be extracted or documented from the implemented tokens, shared components, Ant Design Vue theme, and HTML prototypes, potentially through `/impeccable document`.
- The headless inferences in this file require product-owner review, especially target users, formal accessibility requirements, supported deployment boundaries, and which customized console features are intended for external release.
