"""单阶段 handler 原地重建：复用内存配置，退役旧 handler 并重接外部引用。

首期（阶段 1）支持 ASR 与 TTS 的原地重建；handler 列表长度保持不变，
下游 handler 与发送循环不会收到 PIPELINE_END 级联停机。

队列、stop_event 与角色一律取自 unit 的 PortRegistry：端口名恒指向被替换
handler 的真实队列（含装配期决定的 bypass notifier / visemes 分叉）。
"""

from __future__ import annotations

import logging
from threading import Event, current_thread
from typing import Any

from speech_to_speech.api.openai_realtime.handler_lifecycle import RebuildLauncher
from speech_to_speech.backend_registry import HandlerContext, create_backend_handler
from speech_to_speech.stage_context import StageContextStore

logger = logging.getLogger(__name__)

# role -> (queue_in port, queue_out port)
_STAGE_PORTS: dict[str, tuple[str, str]] = {
    "stt": ("spoken_prompt", "stt_output"),
    "tts": ("lm_processed", "tts_output"),
    "llm": ("text_prompt", "lm_response"),
}

# 装配期在构造之后回注到 handler 上的属性；重建出的新 handler 必须继承。
_CARRIED_ATTRS = (
    "pipeline_index",
    "turn_latency_store",
    "language_capabilities",
    "window_partials_enabled",
    "node_id",
    "unit_index",
)


def build_stt_handlers(stt_handler: Any, context: Any) -> list[Any]:
    """STT 阶段 handler 链：handler + 可选转写通知（本函数保持链位数）。"""
    return [stt_handler]


class StageRebuilder:
    """按 stage 在 PipelineUnit 中就地替换 handler。

    ``lifecycle`` 启动重建出的 handler；没有它时新 handler 只被接线、不会被运行
    （仅供不跑线程的调用方/测试使用）。
    """

    def __init__(self, lifecycle: RebuildLauncher | None = None, *, retire_timeout_s: float = 5.0) -> None:
        self.lifecycle = lifecycle
        self.retire_timeout_s = retire_timeout_s

    def rebuild(self, unit: Any, stage: str) -> dict[str, Any]:
        if stage == "llm":
            return self._rebuild_llm(unit)
        if stage not in ("asr", "tts"):
            raise ValueError(f"unsupported rebuild stage: {stage!r}")
        store: StageContextStore | None = getattr(unit, "stage_context", None)
        if store is None:
            raise ValueError("unit has no stage context; cannot rebuild from memory config")

        kind = "stt" if stage == "asr" else "tts"
        selection = store.selections(stage)
        old = unit.by_role(kind)
        handlers = list(unit.handlers)
        try:
            index = handlers.index(old)
        except ValueError:
            raise RuntimeError(f"{kind} handler is not in unit {getattr(unit, 'index', '?')} handlers") from None

        carried = {name: getattr(old, name) for name in _CARRIED_ATTRS if hasattr(old, name)}
        stop_event = self._stop_event(unit, old)
        self._retire(old)

        context = self._build_context(unit, stop_event, kind)
        new_handler = create_backend_handler(selection, context)
        if stage == "asr":
            rebuilt = build_stt_handlers(new_handler, context)
        else:
            rebuilt = [new_handler]

        # 原位替换：保持列表长度与下游索引稳定；多余 handler 从原链继承。
        handlers[index : index + 1] = rebuilt[:1]
        unit.handlers = handlers
        for name, value in carried.items():
            setattr(new_handler, name, value)

        self._rewire(unit, stage, old, new_handler)
        self._check_wired(unit, kind, new_handler)
        unit.ports.replace_role(kind, new_handler)
        self._launch(new_handler)
        return {"stage": stage, "unitIndex": getattr(unit, "index", None), "replaced": True}

    def _rebuild_llm(self, unit: Any) -> dict[str, Any]:
        """远程 OpenAI 兼容后端受锁重建客户端；本地后端走 handler 重建。"""
        lm = unit.by_role("llm")
        reconfigure = getattr(lm, "reconfigure", None)
        if callable(reconfigure):
            reconfigure()
            return {"stage": "llm", "mode": "client_reconfigure"}
        selection = getattr(getattr(unit, "stage_context", None), "llm", None)
        if selection is None:
            raise ValueError("no llm selection for handler rebuild")
        carried = {name: getattr(lm, name) for name in _CARRIED_ATTRS if hasattr(lm, name)}
        stop_event = self._stop_event(unit, lm)
        index = next(i for i, h in enumerate(unit.handlers) if h is lm)
        self._retire(lm)
        context = self._build_context(unit, stop_event, "llm")
        new_handler = create_backend_handler(selection, context)
        unit.handlers[index] = new_handler
        for name, value in carried.items():
            setattr(new_handler, name, value)
        self._check_wired(unit, "llm", new_handler)
        unit.ports.replace_role("llm", new_handler)
        self._launch(new_handler)
        return {"stage": "llm", "mode": "handler_rebuild"}

    def _retire(self, old: Any) -> None:
        """Stop the old handler's own thread and wait (bounded) for it to exit.

        Waiting first releases the old model before the replacement is loaded
        and keeps the retired handler from emitting next to the new one.
        """
        retire = getattr(old, "retire", None)
        if retire is not None:
            retire()
        else:
            getattr(old, "stop_event", None) and old.stop_event.set()
        thread = getattr(old, "thread", None)
        if thread is None or thread is current_thread():
            return
        thread.join(self.retire_timeout_s)
        if thread.is_alive():
            logger.warning(
                "retired %s thread did not exit within %.1fs; continuing with the rebuild",
                type(old).__name__,
                self.retire_timeout_s,
            )

    def _launch(self, handler: Any) -> None:
        if self.lifecycle is None:
            logger.warning("StageRebuilder has no lifecycle: the rebuilt %s will not be started", type(handler).__name__)
            return
        self.lifecycle.launch(handler)

    def _stop_event(self, unit: Any, old: Any) -> Any:
        """The pipeline-wide stop event; must be read before ``old`` is retired."""
        stop_event = getattr(unit, "stop_event", None)
        if stop_event is None:
            stop_event = getattr(old, "stop_event", None) or Event()
        return stop_event

    def _build_context(self, unit: Any, stop_event: Any, kind: str) -> HandlerContext:
        # 复用 unit 现有队列与 stop_event，构造与启动期一致的 HandlerContext。
        queue_in_port, queue_out_port = _STAGE_PORTS[kind]
        store = unit.stage_context
        return HandlerContext(
            stop_event=stop_event,
            queue_in=unit.ports.queue(queue_in_port),
            queue_out=unit.ports.queue(queue_out_port),
            text_output_queue=getattr(unit, "text_output_queue", None),
            should_listen=getattr(unit, "should_listen", None),
            cancel_scope=getattr(unit, "cancel_scope", None),
            speculative_turns=getattr(unit, "speculative_turns", None),
            pipeline_index=getattr(unit, "index", 0),
            sample_rate=getattr(getattr(store, "vad_kwargs", None), "sample_rate", 16000),
            enable_live_transcription=getattr(
                getattr(store, "module_kwargs", None), "enable_live_transcription", False
            ),
            live_transcription_update_interval=getattr(
                getattr(store, "module_kwargs", None), "live_transcription_update_interval", 0.5
            ),
            detect_llm_output_language=getattr(
                getattr(store, "module_kwargs", None), "detect_llm_output_language", False
            ),
        )

    def _check_wired(self, unit: Any, kind: str, handler: Any) -> None:
        queue_in_port, queue_out_port = _STAGE_PORTS[kind]
        for attr, port in (("queue_in", queue_in_port), ("queue_out", queue_out_port)):
            expected = unit.ports.queue(port)
            if getattr(handler, attr, expected) is not expected:
                raise RuntimeError(f"rewire integrity: rebuilt {kind} handler is not wired to port {port!r}")

    def _rewire(self, unit: Any, stage: str, old: Any, new_handler: Any) -> None:
        if stage == "asr":
            for handler in unit.handlers:
                if getattr(handler, "streaming_stt_sink", None) is old:
                    handler.streaming_stt_sink = new_handler
        # LiveKit / embedded SER 引用在注入协调器时由构造层统一 rewire。
