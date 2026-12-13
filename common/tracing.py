"""Trace one voice session to JSONL and print a per-turn timeline.

One line per event: {"t": seconds since session start, "type": ..., ...}.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from .paths import TRACES_DIR

_METRIC_LOGGERS = ("stt_metrics", "llm_metrics", "tts_metrics", "eou_metrics",
                   "eot_inference_metrics", "interruption_metrics")


def _ms(value: float | None) -> str:
    return "-" if value is None else f"{value * 1000:.0f}ms"


def format_user_turn(text: str, metrics: dict[str, Any]) -> str:
    return (
        f"USER  {text!r}\n"
        f"      transcript +{_ms(metrics.get('transcription_delay'))}"
        f" | end of turn +{_ms(metrics.get('end_of_turn_delay'))}"
        f" | on_user_turn_completed {_ms(metrics.get('on_user_turn_completed_delay'))}"
    )


def format_agent_turn(text: str, metrics: dict[str, Any], interrupted: bool) -> str:
    mark = "  [INTERRUPTED]" if interrupted else ""
    return (
        f"AGENT {text!r}{mark}\n"
        f"      LLM first token {_ms(metrics.get('llm_node_ttft'))}"
        f" | TTS first byte {_ms(metrics.get('tts_node_ttfb'))}"
        f" | user-stopped -> agent-speaking {_ms(metrics.get('e2e_latency'))}"
    )


class _EotLogHandler(logging.Handler):
    """The turn detector's probability is only exposed in a debug log record."""

    def __init__(self, tracer: Tracer) -> None:
        super().__init__(level=logging.DEBUG)
        self._tracer = tracer

    def emit(self, record: logging.LogRecord) -> None:
        if record.msg != "eot prediction":
            return
        self._tracer.record(
            "eot_prediction",
            probability=getattr(record, "probability", None),
            threshold=getattr(record, "unlikely_threshold", None),
            endpointing_delay=getattr(record, "endpointing_delay", None),
            language=getattr(record, "language", None),
        )


class Tracer:
    def __init__(self, name: str, *, echo: bool = True, directory: Path = TRACES_DIR) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        # The process id keeps two runs started in the same second apart.
        self.path = directory / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}-{os.getpid()}.jsonl"
        self._file = self.path.open("a", encoding="utf-8")
        self.start = time.time()
        self._echo = echo
        self._handler: logging.Handler | None = None
        self.records: list[dict[str, Any]] = []

    def record(self, type_: str, **data: Any) -> None:
        entry = {"t": round(time.time() - self.start, 3), "type": type_, **data}
        self.records.append(entry)
        if not self._file.closed:
            self._file.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
            self._file.flush()

    def _print(self, text: str) -> None:
        if self._echo:
            print(f"[{time.time() - self.start:7.2f}s] {text}", flush=True)

    # -- wiring ---------------------------------------------------------------

    def attach(self, session: Any) -> None:
        """Subscribe to a session. Call before `session.start()`."""
        lk_logger = logging.getLogger("livekit.agents")
        self._handler = _EotLogHandler(self)
        lk_logger.addHandler(self._handler)
        lk_logger.setLevel(logging.DEBUG)

        @session.on("user_state_changed")
        def _user_state(ev):
            self.record("user_state", old=ev.old_state, new=ev.new_state)

        @session.on("agent_state_changed")
        def _agent_state(ev):
            self.record("agent_state", old=ev.old_state, new=ev.new_state)

        @session.on("user_input_transcribed")
        def _transcript(ev):
            self.record("transcript", text=ev.transcript, final=ev.is_final, language=ev.language)

        @session.on("conversation_item_added")
        def _item(ev):
            item = ev.item
            if getattr(item, "type", None) != "message" or item.role not in ("user", "assistant"):
                return
            text = item.text_content or ""
            metrics = dict(item.metrics or {})
            self.record(
                "message",
                role=item.role,
                text=text,
                interrupted=item.interrupted,
                metrics=metrics,
            )
            if item.role == "user":
                self._print(format_user_turn(text, metrics))
            else:
                self._print(format_agent_turn(text, metrics, item.interrupted))

        @session.on("speech_created")
        def _speech(ev):
            self.record("speech_created", source=ev.source, user_initiated=ev.user_initiated)

        @session.on("overlapping_speech")
        def _overlap(ev):
            self.record(
                "overlapping_speech",
                is_interruption=ev.is_interruption,
                probability=ev.probability,
                detection_delay=ev.detection_delay,
            )
            kind = "interruption" if ev.is_interruption else "backchannel (ignored)"
            self._print(f"OVERLAP {kind}, probability {ev.probability:.2f}")

        @session.on("agent_false_interruption")
        def _false_interruption(ev):
            self.record("false_interruption", resumed=ev.resumed)
            self._print(f"FALSE INTERRUPTION (resumed={ev.resumed})")

        @session.on("session_usage_updated")
        def _usage(ev):
            self.record("usage", usage=[u.model_dump() for u in ev.usage.model_usage])

        @session.on("error")
        def _error(ev):
            self.record("error", error=str(ev.error))
            self._print(f"ERROR {ev.error}")

    def attach_components(self, *components: Any) -> None:
        """Per-plugin metrics (request level, finer than the per-turn numbers)."""

        def _metrics(m):
            if m.type in _METRIC_LOGGERS:
                self.record("component_metrics", metrics=m.model_dump(mode="json"))

        for component in components:
            if hasattr(component, "on"):
                component.on("metrics_collected", _metrics)

    def close(self) -> None:
        if self._handler:
            logging.getLogger("livekit.agents").removeHandler(self._handler)
            self._handler = None
        self._file.close()
