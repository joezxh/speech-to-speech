"""Process-global manager for read-only streaming-KV probes (W3).

:class:`KVProbeManager` is the single integration point between the engine's
observer seams (transcription / speech / audio / history-invalidation
callbacks) and the DuplexKit bridge client + observability sinks.

Phase-1 contract (plan §5 W3 / §6.1):

* **Read-only**: the manager never touches engine turn control, response
  queues, cancel scopes or response creation. ``kv_probe_controls_turn`` is
  accepted and hot-reloadable but ``snapshot()`` always reports
  ``controls_turn_active=False`` until Phase 2.
* **Never raises into the pipeline**: every public callback swallows all
  exceptions and turns them into an ``event_type="error"`` event.
* **Triple sink per event**: bounded :class:`RingBuffer`, in-process
  :class:`ProbeBroker` (WS/SSE fan-out) and one ``KV_PROBE`` machine log line.
* **Per-session LCP state** keyed by ``session_id`` (``"default"`` when absent)
  and per-session throttle state.
* Default-off semantics are owned by the assembly layer: the manager itself
  can always be constructed/started in tests; ``s2s_pipeline`` only creates and
  starts one when ``enable_streaming_kv_probe`` is true.

A process-level registry (:func:`register_manager` / :func:`get_manager`)
decouples the internal HTTP router from pipeline assembly, and a pending-config
store covers the "disabled at boot, PATCH arrives" degraded path.
"""

from __future__ import annotations

import base64
import dataclasses
import logging
import os
import struct
import threading
import time
from typing import Any, Callable

from speech_to_speech.LLM.lcp_session_state import LcpSessionState
from speech_to_speech.arguments_classes.streaming_kv_probe_arguments import (
    KV_PROBE_FIELD_NAMES,
    kv_probe_default_config,
)
from speech_to_speech.pipeline.kv_probe_observability import (
    ProbeBroker,
    RingBuffer,
    emit_kv_probe,
    get_probe_broker,
    get_probe_ring,
    summarize,
)
from speech_to_speech.unified_settings import get_settings

__all__ = [
    "KVProbeManager",
    "register_manager",
    "get_manager",
    "unregister_manager",
    "store_pending_config",
    "take_pending_config",
    "get_pending_config",
    "pipeline_event_listener",
    "install_kv_probe_manager",
    "bind_chat_to_manager",
    "coerce_manager_config",
]

logger = logging.getLogger(__name__)

# Event-type vocabulary (see module docstring / handoff contract).
EVENT_PARTIAL = "partial_probe"
EVENT_FINAL = "final_probe"
EVENT_DECISION = "decision"
EVENT_ERROR = "error"
EVENT_LCP_INVALIDATE = "lcp_invalidate"
EVENT_OVERLAP = "overlap_probe"

_BOOL_FIELDS = {
    "enable_streaming_kv_probe",
    "kv_probe_enable_audio",
    "kv_probe_overlap_enabled",
    "kv_probe_controls_turn",
    "kv_probe_prefetch_hint",
    "kv_lcp_enabled",
    "kv_lcp_suffix_only",
}
_INT_FIELDS = {
    "kv_probe_bridge_timeout_ms",
    "kv_probe_throttle_ms",
    "kv_probe_min_interval_ms",
    "kv_probe_ring_size",
}
_FLOAT_FIELDS = {"kv_backchannel_threshold"}
_STR_FIELDS = {"kv_probe_bridge_url", "kv_lcp_allowed_hosts"}


class _CharTokenizer:
    """Zero-dependency fallback tokenizer (Unicode code points).

    Used only when the assembly layer has not injected the real model
    tokenizer. It keeps LCP statistics meaningful (character-prefix reuse)
    without importing torch/transformers.
    """

    def encode(self, text: str) -> list[int]:
        return [ord(ch) for ch in str(text)]


_CHAR_TOKENIZER = _CharTokenizer()


class KVProbeManager:
    """Thread-safe observer/probe coordinator (one per engine process)."""

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        *,
        bridge_client: Any | None = None,
        ring: RingBuffer | None = None,
        broker: ProbeBroker | None = None,
        lcp_factory: Callable[[str], LcpSessionState] = LcpSessionState,
    ) -> None:
        self.config: dict[str, Any] = kv_probe_default_config()
        if config:
            for key, value in config.items():
                if key in KV_PROBE_FIELD_NAMES:
                    self.config[key] = value

        # Injectable seams (tests pass FakeBridge / private ring / broker).
        self._bridge: Any | None = bridge_client
        self._owns_bridge: bool = bridge_client is None
        self.ring: RingBuffer = ring if ring is not None else get_probe_ring(
            int(self.config["kv_probe_ring_size"])
        )
        self.broker: ProbeBroker = broker if broker is not None else get_probe_broker()
        self._lcp_factory = lcp_factory

        # Optional real tokenizer injected by the assembly layer (W4 gap).
        self.tokenizer: Any | None = None

        self._sessions: dict[str, LcpSessionState] = {}
        self._sessions_lock = threading.RLock()
        self._last_probe_mono: dict[str, float] = {}
        self._pending: dict[str, dict[str, Any]] = {}
        self._dropped_partials: dict[str, int] = {}

        self._lifecycle_lock = threading.RLock()
        self._started = False
        self._stop_event = threading.Event()

    # ── lifecycle ─────────────────────────────────────────────────────────

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        """Idempotent start: mark active and register the process singleton."""
        with self._lifecycle_lock:
            if self._started:
                return
            self._started = True
            self._stop_event.clear()
            register_manager(self)
            logger.info(
                "KVProbeManager started (bridge=%s, throttle_ms=%s, lcp=%s)",
                self.config.get("kv_probe_bridge_url"),
                self.config.get("kv_probe_throttle_ms"),
                self.config.get("kv_lcp_enabled"),
            )

    def stop(self) -> None:
        """Idempotent stop: drop pending work, unregister, close owned client."""
        with self._lifecycle_lock:
            was_started = self._started
            self._started = False
            self._stop_event.set()
            with self._sessions_lock:
                self._pending.clear()
            if was_started:
                unregister_manager(self)
            if self._bridge is not None and self._owns_bridge:
                close = getattr(self._bridge, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:  # noqa: BLE001
                        logger.debug("bridge close failed", exc_info=True)
                self._bridge = None

    # ── config / snapshot ─────────────────────────────────────────────────

    def public_config(self) -> dict[str, Any]:
        """Return a JSON-safe copy of the active flat config (no secrets)."""
        return dict(self.config)

    def snapshot(self, session_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        """State-endpoint payload: enabled flag, config, stats and events."""
        limit = max(0, int(limit))
        events = self.ring.events(limit=limit, session_id=session_id)
        stats_events = self.ring.events(session_id=session_id)
        with self._sessions_lock:
            if session_id is None:
                sessions = [state.snapshot() for state in self._sessions.values()]
            else:
                state = self._sessions.get(session_id)
                sessions = [state.snapshot()] if state is not None else []
        return {
            "enabled": bool(self._started),
            # Phase 1 read-only: control wiring is explicitly a Phase 2 item.
            "controls_turn_active": False,
            "config": self.public_config(),
            "stats": summarize(stats_events),
            "events": events,
            "sessions": sessions,
        }

    def apply_config_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        """Validate + hot-apply a flat whitelist patch.

        Returns ``{"applied": [field, ...], "failed": [{"field", "reason"}]}``.
        ``enable_streaming_kv_probe`` transitions call :meth:`start`/:meth:`stop`.
        Bridge URL/timeout changes lazily rebuild an internally owned client.
        """
        if not isinstance(patch, dict):
            return {"applied": [], "failed": [{"field": "*", "reason": "patch_must_be_object"}]}

        applied: list[str] = []
        failed: list[dict[str, str]] = []
        bridge_connection_changed = False

        for field_name, raw_value in patch.items():
            if field_name not in KV_PROBE_FIELD_NAMES:
                failed.append({"field": str(field_name), "reason": "unknown_field"})
                continue
            try:
                value = self._coerce(field_name, raw_value)
            except (TypeError, ValueError) as exc:
                failed.append({"field": field_name, "reason": f"invalid_value:{exc}"})
                continue

            old_value = self.config.get(field_name)
            self.config[field_name] = value
            applied.append(field_name)

            if field_name in ("kv_probe_bridge_url", "kv_probe_bridge_timeout_ms") and old_value != value:
                bridge_connection_changed = True
            if field_name == "kv_probe_ring_size" and old_value != value:
                resize = getattr(self.ring, "resize", None)
                if callable(resize):
                    try:
                        resize(int(value))
                    except Exception:  # noqa: BLE001
                        logger.debug("ring resize failed", exc_info=True)

        if bridge_connection_changed and self._owns_bridge and self._bridge is not None:
            # Lazy rebuild: close the old owned client; next probe creates one.
            try:
                self._bridge.close()
            except Exception:  # noqa: BLE001
                pass
            self._bridge = None

        if "enable_streaming_kv_probe" in applied:
            if self.config["enable_streaming_kv_probe"]:
                self.start()
            else:
                self.stop()

        return {"applied": applied, "failed": failed}

    @staticmethod
    def _coerce(field_name: str, value: Any) -> Any:
        if field_name in _BOOL_FIELDS:
            if not isinstance(value, bool):
                raise ValueError("expected boolean")
            return value
        if field_name in _INT_FIELDS:
            if isinstance(value, bool) or not isinstance(value, int):
                # Accept integral floats from JSON clients (e.g. 240.0).
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                else:
                    raise ValueError("expected integer")
            if field_name == "kv_probe_bridge_timeout_ms" and value <= 0:
                raise ValueError("must be > 0")
            if field_name in ("kv_probe_throttle_ms", "kv_probe_min_interval_ms") and value < 0:
                raise ValueError("must be >= 0")
            if field_name == "kv_probe_ring_size" and not (1 <= value <= 100_000):
                raise ValueError("must be within [1, 100000]")
            return value
        if field_name in _FLOAT_FIELDS:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("expected number")
            value = float(value)
            if not 0.0 <= value <= 1.0:
                raise ValueError("must be within [0, 1]")
            return value
        if field_name in _STR_FIELDS:
            if not isinstance(value, str):
                raise ValueError("expected string")
            return value
        return value

    # ── observer entry points (all non-blocking / exception-isolated) ─────

    def on_partial_transcription(
        self,
        text: str,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        sid = session_id or "default"
        try:
            if not self._started:
                return None
            if not text:
                return None
            if not self._gate_allows(sid, EVENT_PARTIAL):
                with self._sessions_lock:
                    self._pending[sid] = {
                        "text": text,
                        "turn_id": turn_id,
                        "turn_revision": turn_revision,
                        "ts": time.time(),
                    }
                    self._dropped_partials[sid] = self._dropped_partials.get(sid, 0) + 1
                return None
            return self._run_text_probe(
                text,
                sid,
                turn_id,
                turn_revision,
                EVENT_PARTIAL,
            )
        except Exception as exc:  # noqa: BLE001 - never propagate into the pipeline
            return self._emit_error(sid, "on_partial_transcription", exc, turn_id, turn_revision)

    def on_transcription_completed(
        self,
        text: str,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        sid = session_id or "default"
        try:
            if not self._started:
                return None
            with self._sessions_lock:
                self._pending.pop(sid, None)
            return self._run_text_probe(
                text or "",
                sid,
                turn_id,
                turn_revision,
                EVENT_FINAL,
                force=True,
            )
        except Exception as exc:  # noqa: BLE001
            return self._emit_error(sid, "on_transcription_completed", exc, turn_id, turn_revision)

    def on_speech_started(
        self,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        return self._emit_lifecycle_decision(
            session_id or "default", "speech_started", turn_id, turn_revision
        )

    def on_speech_stopped(
        self,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        return self._emit_lifecycle_decision(
            session_id or "default", "speech_stopped", turn_id, turn_revision
        )

    def on_audio_frame(
        self,
        pcm_float32: Any,
        sample_rate: int | None = None,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        sid = session_id or "default"
        try:
            if not self._started or not self.config.get("kv_probe_enable_audio"):
                return None
            if not self._gate_allows(sid, EVENT_PARTIAL):
                return None
            pcm_b64 = self._encode_pcm_b64(pcm_float32)
            if pcm_b64 is None:
                return None
            return self._run_probe(
                sid=sid,
                turn_id=turn_id,
                turn_revision=turn_revision,
                event_type=EVENT_PARTIAL,
                text=None,
                pcm_f32_b64=pcm_b64,
            )
        except Exception as exc:  # noqa: BLE001
            return self._emit_error(sid, "on_audio_frame", exc, turn_id, turn_revision)

    def on_turn_cancel(
        self,
        reason: str | None = None,
        session_id: str | None = None,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        sid = session_id or "default"
        try:
            if not self._started:
                return None
            # Phase 1 read-only: do NOT call bridge.cancel / engine cancel
            # scope. Record the decision locally only.
            return self._emit_event(
                event_type=EVENT_DECISION,
                sid=sid,
                turn_id=turn_id,
                turn_revision=turn_revision,
                decision="turn_cancel",
                probabilities=None,
                lcp=None,
                bridge={"status": "skipped", "reason": "phase1_read_only", "cancel_reason": reason},
            )
        except Exception as exc:  # noqa: BLE001
            return self._emit_error(sid, "on_turn_cancel", exc, turn_id, turn_revision)

    def on_history_invalidated(
        self,
        reason: str | None = None,
        session_id: str | None = None,
        **_extra: Any,
    ) -> dict[str, Any] | None:
        sid = session_id or "default"
        try:
            if not self._started:
                return None
            reason_text = str(reason) if reason is not None else "unspecified"
            with self._sessions_lock:
                state = self._session_state_locked(sid)
                state.invalidate(reason_text)
                self._last_probe_mono.pop(sid, None)
                self._pending.pop(sid, None)
                lcp_snapshot = state.snapshot()
            return self._emit_event(
                event_type=EVENT_LCP_INVALIDATE,
                sid=sid,
                turn_id=None,
                turn_revision=None,
                decision="lcp_invalidate",
                probabilities=None,
                lcp={
                    "prefix_id": lcp_snapshot["prefix_id"],
                    "version": lcp_snapshot["version"],
                    "reason": reason_text,
                },
                bridge={"status": "local", "reason": reason_text},
            )
        except Exception as exc:  # noqa: BLE001
            return self._emit_error(sid, "on_history_invalidated", exc)

    # ── internals ─────────────────────────────────────────────────────────

    def _session_state_locked(self, sid: str) -> LcpSessionState:
        state = self._sessions.get(sid)
        if state is None:
            state = self._lcp_factory(sid)
            self._sessions[sid] = state
        return state

    def _gate_allows(self, sid: str, event_type: str) -> bool:
        """Per-session throttle/hard-interval gate for partial probes."""
        if event_type != EVENT_PARTIAL:
            return True
        required_ms = max(
            float(self.config.get("kv_probe_throttle_ms", 240)),
            float(self.config.get("kv_probe_min_interval_ms", 120)),
        )
        now = time.monotonic()
        last = self._last_probe_mono.get(sid)
        if last is not None and (now - last) * 1000.0 < required_ms:
            return False
        self._last_probe_mono[sid] = now
        return True

    def _run_text_probe(
        self,
        text: str,
        sid: str,
        turn_id: str | None,
        turn_revision: int | None,
        event_type: str,
        *,
        force: bool = False,
    ) -> dict[str, Any] | None:
        lcp_block = self._build_lcp_block(sid, text)
        return self._run_probe(
            sid=sid,
            turn_id=turn_id,
            turn_revision=turn_revision,
            event_type=event_type,
            text=text,
            lcp_block=lcp_block,
            force=force,
        )

    def _build_lcp_block(self, sid: str, text: str) -> dict[str, Any] | None:
        if not self.config.get("kv_lcp_enabled", True):
            return None
        with self._sessions_lock:
            state = self._session_state_locked(sid)
            tokenizer = self.tokenizer if self.tokenizer is not None else _CHAR_TOKENIZER
            mode = "token" if self.tokenizer is not None else "char_fallback"
            diff = state.apply_hypothesis(text, tokenizer)
            if diff is None:
                return None
            snap = state.snapshot()
            block = dict(diff.to_dict())
            block.update(
                {
                    "mode": mode,
                    "prefix_id": snap["prefix_id"],
                    "version": snap["version"],
                    "n_reused": snap["n_reused"],
                    "n_decoded": snap["n_decoded"],
                }
            )
            return block

    def _get_bridge(self) -> Any:
        if self._bridge is None:
            from speech_to_speech.LLM.duplex_kv_bridge_client import DuplexKVBridgeClient

            self._bridge = DuplexKVBridgeClient(
                base_url=str(self.config["kv_probe_bridge_url"]),
                timeout_ms=float(self.config["kv_probe_bridge_timeout_ms"]),
            )
            self._owns_bridge = True
        return self._bridge

    def _run_probe(
        self,
        *,
        sid: str,
        turn_id: str | None,
        turn_revision: int | None,
        event_type: str,
        text: str | None,
        pcm_f32_b64: str | None = None,
        lcp_block: dict[str, Any] | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        bridge = self._get_bridge()
        started = time.perf_counter()
        response: dict[str, Any] = {}
        error: Exception | None = None
        try:
            response = bridge.push_probe(
                text=text,
                pcm_f32_b64=pcm_f32_b64,
                session_id=sid,
            ) or {}
        except Exception as exc:  # noqa: BLE001 - converted to an error event
            error = exc
        probe_ms = round((time.perf_counter() - started) * 1000.0, 3)

        if error is not None:
            return self._emit_error(
                sid,
                "bridge.push_probe",
                error,
                turn_id,
                turn_revision,
                probe_ms=probe_ms,
                lcp=lcp_block,
            )

        probabilities = self._extract_probabilities(response)
        decision = self._argmax_decision(probabilities)
        threshold = float(self.config.get("kv_backchannel_threshold", 0.92))
        backchannel_candidate = bool(
            probabilities and probabilities.get("B", 0.0) >= threshold
        )
        bridge_block = {
            "status": "ok",
            "endpoint": "/v1/duplex/turn/push_probe",
            "probed": bool(response.get("probed", True)),
            "server_step_ms": response.get("step_ms"),
            "bc_text": response.get("bc_text") or None,
            "backchannel_candidate": backchannel_candidate,
        }
        return self._emit_event(
            event_type=event_type,
            sid=sid,
            turn_id=turn_id,
            turn_revision=turn_revision,
            decision=decision,
            probabilities=probabilities,
            lcp=lcp_block,
            probe_ms=probe_ms,
            bridge=bridge_block,
        )

    @staticmethod
    def _extract_probabilities(response: dict[str, Any]) -> dict[str, float] | None:
        if not isinstance(response, dict) or not response:
            return None
        # Preferred flat bridge shape: p_w/p_b/p_s/p_i.
        flat_keys = {"W": "p_w", "B": "p_b", "S": "p_s", "I": "p_i"}
        if any(key in response for key in flat_keys.values()):
            probs: dict[str, float] = {}
            for tag, source_key in flat_keys.items():
                try:
                    probs[tag] = round(float(response.get(source_key) or 0.0), 4)
                except (TypeError, ValueError):
                    probs[tag] = 0.0
            return probs
        nested = response.get("probabilities") or response.get("probs")
        if isinstance(nested, dict):
            normalized: dict[str, float] = {}
            for key, value in nested.items():
                tag = str(key).upper()
                if tag in ("W", "B", "S", "I"):
                    try:
                        normalized[tag] = round(float(value), 4)
                    except (TypeError, ValueError):
                        continue
            if normalized:
                for tag in ("W", "B", "S", "I"):
                    normalized.setdefault(tag, 0.0)
                return normalized
        return None

    @staticmethod
    def _argmax_decision(probabilities: dict[str, float] | None) -> str | None:
        if not probabilities:
            return None
        return max(probabilities, key=lambda tag: probabilities[tag])

    def _emit_lifecycle_decision(
        self,
        sid: str,
        decision: str,
        turn_id: str | None,
        turn_revision: int | None,
    ) -> dict[str, Any] | None:
        try:
            if not self._started:
                return None
            return self._emit_event(
                event_type=EVENT_DECISION,
                sid=sid,
                turn_id=turn_id,
                turn_revision=turn_revision,
                decision=decision,
                probabilities=None,
                lcp=None,
                bridge={"status": "local", "reason": "speech_lifecycle"},
            )
        except Exception as exc:  # noqa: BLE001
            return self._emit_error(sid, f"on_{decision}", exc, turn_id, turn_revision)

    def _emit_error(
        self,
        sid: str,
        source: str,
        exc: BaseException,
        turn_id: str | None = None,
        turn_revision: int | None = None,
        *,
        probe_ms: float | None = None,
        lcp: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Last-resort guard: error reporting itself must never raise.
        try:
            logger.debug("KVProbeManager error in %s", source, exc_info=True)
            return self._emit_event(
                event_type=EVENT_ERROR,
                sid=sid or "default",
                turn_id=turn_id,
                turn_revision=turn_revision,
                decision="error",
                probabilities=None,
                lcp=lcp,
                probe_ms=probe_ms,
                bridge={
                    "status": "error",
                    "source": source,
                    "error_type": type(exc).__name__,
                    "message": str(exc)[:200],
                },
            )
        except Exception:  # noqa: BLE001
            return None

    def _emit_event(
        self,
        *,
        event_type: str,
        sid: str,
        turn_id: str | None,
        turn_revision: int | None,
        decision: str | None,
        probabilities: dict[str, Any] | None,
        bridge: dict[str, Any],
        lcp: dict[str, Any] | None = None,
        probe_ms: float | None = None,
    ) -> dict[str, Any]:
        event: dict[str, Any] = {
            "version": 1,
            "type": "kv_probe",
            "event_type": event_type,
            "session_id": sid or "default",
            "turn_id": turn_id,
            "turn_revision": turn_revision,
            "ts": time.time(),
            "lcp": lcp,
            "probe_ms": probe_ms,
            "decision": decision,
            "probabilities": probabilities,
            "bridge": bridge,
        }
        # Sink 1: bounded ring for /internal/kv-probe/state.
        try:
            self.ring.add(event)
        except Exception:  # noqa: BLE001
            logger.debug("probe ring add failed", exc_info=True)
        # Sink 2: pub/sub for SSE/WS incremental forwarding (never blocks).
        try:
            self.broker.publish(event)
        except Exception:  # noqa: BLE001
            logger.debug("probe broker publish failed", exc_info=True)
        # Sink 3: KV_PROBE machine line into pipeline-stdout.log.
        try:
            emit_kv_probe(event)
        except Exception:  # noqa: BLE001
            logger.debug("emit_kv_probe failed", exc_info=True)
        return event

    @staticmethod
    def _encode_pcm_b64(pcm_float32: Any) -> str | None:
        """Best-effort float32 PCM -> base64 little-endian bytes."""
        try:
            try:
                import numpy as np  # local import: numpy is already a core dep

                raw = np.asarray(pcm_float32, dtype="<f4").tobytes()
            except ImportError:
                if not pcm_float32:
                    return None
                raw = struct.pack(f"<{len(pcm_float32)}f", *[float(x) for x in pcm_float32])
            if not raw:
                return None
            return base64.b64encode(raw).decode("ascii")
        except Exception:  # noqa: BLE001
            return None


# ── process-level manager registry ─────────────────────────────────────────

_registry_lock = threading.Lock()
_process_manager: KVProbeManager | None = None


def register_manager(manager: KVProbeManager) -> None:
    global _process_manager
    with _registry_lock:
        _process_manager = manager


def get_manager() -> KVProbeManager | None:
    return _process_manager


def unregister_manager(manager: KVProbeManager | None = None) -> None:
    """Clear the singleton. Pass a manager to only clear if it is the current one."""
    global _process_manager
    with _registry_lock:
        if manager is None or _process_manager is manager:
            _process_manager = None


# ── pending config (PATCH-before-start degraded path) ──────────────────────

_pending_lock = threading.Lock()
_pending_config: dict[str, Any] = {}


def _unwrap_patch(patch: dict[str, Any]) -> dict[str, Any]:
    if isinstance(patch, dict) and isinstance(patch.get("kv_probe"), dict):
        return dict(patch["kv_probe"])
    return dict(patch)


def store_pending_config(patch: dict[str, Any]) -> dict[str, Any]:
    """Merge a flat (or ``{"kv_probe": {...}}``) patch into process pending store."""
    flat = _unwrap_patch(patch)
    with _pending_lock:
        for key, value in flat.items():
            if key in KV_PROBE_FIELD_NAMES:
                _pending_config[key] = value
        return dict(_pending_config)


def get_pending_config() -> dict[str, Any]:
    with _pending_lock:
        return dict(_pending_config)


def take_pending_config() -> dict[str, Any]:
    with _pending_lock:
        copied = dict(_pending_config)
        _pending_config.clear()
        return copied


# ── engine assembly helpers (s2s_pipeline / configured_runtime / service) ──


def coerce_manager_config(config: Any) -> dict[str, Any]:
    """Merge a dict / StreamingKVProbeArguments / attribute object over defaults."""
    merged = kv_probe_default_config()
    if config is None:
        return merged
    if dataclasses.is_dataclass(config) and not isinstance(config, type):
        data: dict[str, Any] = dataclasses.asdict(config)
    elif isinstance(config, dict):
        data = config
    else:
        data = {
            name: getattr(config, name)
            for name in KV_PROBE_FIELD_NAMES
            if hasattr(config, name)
        }
    for key, value in data.items():
        if key in KV_PROBE_FIELD_NAMES:
            merged[key] = value
    return merged


def pipeline_event_listener(conn_id: str | None, event: Any) -> None:
    """Map the engine's generic PipelineEvent stream onto manager callbacks.

    Registered through ``pipeline.observe.hooks.add_pipeline_event_listener``.
    This function is a stable module-level token (add/remove dedupe on it) and
    must never raise: the hooks dispatcher already isolates listeners, and the
    attribute extraction here is defensive as well.
    """
    try:
        manager = get_manager()
        if manager is None or not manager.started:
            return
        event_name = type(event).__name__
        session_id = conn_id or getattr(event, "session_id", None)
        turn_id = getattr(event, "turn_id", None)
        turn_revision = getattr(event, "turn_revision", None)
        kwargs = {
            "session_id": session_id,
            "turn_id": turn_id,
            "turn_revision": turn_revision,
        }
        if event_name == "PartialTranscriptionEvent":
            manager.on_partial_transcription(getattr(event, "delta", "") or "", **kwargs)
        elif event_name == "TranscriptionCompletedEvent":
            manager.on_transcription_completed(getattr(event, "transcript", "") or "", **kwargs)
        elif event_name == "SpeechStartedEvent":
            manager.on_speech_started(**kwargs)
        elif event_name == "SpeechStoppedEvent":
            manager.on_speech_stopped(**kwargs)
    except Exception:  # noqa: BLE001 - observer path never breaks the pipeline
        logger.debug("KV probe pipeline event listener failed", exc_info=True)


def _watch_stop_event(stop_event: Any, manager: KVProbeManager, registered: bool) -> None:
    try:
        stop_event.wait()
    except Exception:  # noqa: BLE001
        logger.debug("KV probe stop watch wait failed", exc_info=True)
    finally:
        if registered:
            try:
                from speech_to_speech.pipeline.observe.hooks import remove_pipeline_event_listener

                remove_pipeline_event_listener(pipeline_event_listener)
            except Exception:  # noqa: BLE001
                logger.debug("KV probe listener removal failed", exc_info=True)
        try:
            manager.stop()
        except Exception:  # noqa: BLE001
            logger.debug("KV probe manager stop failed", exc_info=True)


def install_kv_probe_manager(
    config: Any = None,
    *,
    stop_event: Any = None,
    register_listener: bool = True,
) -> KVProbeManager | None:
    """Create/start the process KVProbeManager when explicitly enabled.

    Default-off contract: returns ``None`` and installs nothing unless
    ``enable_streaming_kv_probe`` is true in the resolved config. The
    ``DUPLEX_KV_BRIDGE_URL`` environment variable may override only the bridge
    URL; it never flips the enable switch. When ``stop_event`` is provided a
    daemon watcher removes the hooks listener and stops the manager when the
    engine's shared stop event is set (ThreadManager calls ``stop_event.set()``
    on managed units but does not know about this sidecar).
    """
    cfg = coerce_manager_config(config)
    if not cfg.get("enable_streaming_kv_probe"):
        return None
    env_bridge_url = get_settings().get_str("integrations.observability.duplex_kv_bridge_url", "").strip()
    if env_bridge_url:
        cfg["kv_probe_bridge_url"] = env_bridge_url
    manager = KVProbeManager(cfg)
    manager.start()
    if register_listener:
        from speech_to_speech.pipeline.observe.hooks import add_pipeline_event_listener

        add_pipeline_event_listener(pipeline_event_listener)
    if stop_event is not None and hasattr(stop_event, "wait"):
        watcher = threading.Thread(
            target=_watch_stop_event,
            args=(stop_event, manager, register_listener),
            name="kv-probe-stop-watch",
            daemon=True,
        )
        watcher.start()
    return manager


def bind_chat_to_manager(chat: Any, session_id: str) -> Callable[[], None] | None:
    """Bridge a per-connection Chat's history-change notifications to the manager.

    Returns a zero-argument ``detach`` callable (used on ``unregister``) or
    ``None`` when no process manager is active or the chat lacks the listener
    API. Attaching only while a manager exists preserves the default-off /
    no-subscription contract. The Chat keeps the listener in an instance list;
    the returned detach removes it to avoid Chat retention after disconnect.
    """
    manager = get_manager()
    if manager is None or not manager.started:
        return None
    add_listener = getattr(chat, "add_history_listener", None)
    remove_listener = getattr(chat, "remove_history_listener", None)
    if not callable(add_listener) or not callable(remove_listener):
        return None

    def _on_history_changed(reason: str, detail: dict[str, Any] | None = None) -> None:
        try:
            active = get_manager()
            if active is not None:
                active.on_history_invalidated(reason, session_id=session_id)
        except Exception:  # noqa: BLE001 - observer failures never reach Chat callers
            logger.debug("KV probe history listener failed for session %s", session_id, exc_info=True)

    add_listener(_on_history_changed)

    def detach() -> None:
        try:
            remove_listener(_on_history_changed)
        except Exception:  # noqa: BLE001
            logger.debug("KV probe history listener detach failed", exc_info=True)

    return detach
