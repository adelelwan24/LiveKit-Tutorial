"""Turn a trace into conversation turns. Used by the dashboard and tools/compare.py.

All times are seconds since the trace started.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .text import normalize_digits

METRICS = (
    "transcription_delay",
    "end_of_turn_delay",
    "llm_node_ttft",
    "tts_node_ttfb",
    "e2e_latency",
)
EVENT_TYPES = ("eot_prediction", "overlapping_speech", "false_interruption", "error")


def read_trace(path: Path) -> list[dict[str, Any]]:
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            pass  # the agent may be half way through writing the last line
    return records


def meta_of(records: list[dict[str, Any]]) -> dict[str, Any]:
    return next((r for r in records if r["type"] == "meta"), {})


def build_turns(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A turn is a user message and the agent message that follows it."""
    epoch = meta_of(records).get("epoch")

    def rel(value: float | None) -> float | None:
        return None if value is None or epoch is None else round(value - epoch, 3)

    turns: list[dict[str, Any]] = []
    for record in records:
        if record["type"] != "message":
            continue
        metrics = record.get("metrics") or {}
        role = "user" if record["role"] == "user" else "agent"
        part = {
            "text": record.get("text", ""),
            "start": rel(metrics.get("started_speaking_at")),
            "end": rel(metrics.get("stopped_speaking_at")),
            "interrupted": record.get("interrupted", False),
        }
        if role == "user" or not turns or turns[-1]["agent"]:
            turns.append({"user": None, "agent": None, "metrics": {}})
        turns[-1][role] = part
        turns[-1]["metrics"].update({k: metrics[k] for k in METRICS if k in metrics})
    return turns


def events_of(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r["type"] in EVENT_TYPES]


def stop_delays(records: list[dict[str, Any]]) -> list[float]:
    """How long the agent kept talking each time the user started talking over it.

    Includes pauses that were later resumed: that is still silence the caller heard.
    """
    delays, agent, since, ended = [], None, None, None
    for r in records:
        if r["type"] == "agent_state":
            agent = r["new"]
            if since is not None and agent != "speaking":
                # A stop long after the sound ended is the reply finishing by itself.
                if ended is None or r["t"] - ended <= 2.0:
                    delays.append(round(r["t"] - since, 3))
                since = None
        elif r["type"] == "user_state":
            if r["new"] == "speaking" and agent == "speaking":
                since, ended = r["t"], None
            elif r["new"] == "listening":
                ended = r["t"]
    return delays


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    turns = build_turns(records)
    summary: dict[str, Any] = {
        "user_turns": sum(1 for t in turns if t["user"]),
        "interrupted": sum(1 for t in turns if t["agent"] and t["agent"]["interrupted"]),
        "false_interruptions": sum(1 for r in records if r["type"] == "false_interruption"),
    }
    delays = stop_delays(records)
    first = next((t["user"]["text"] for t in turns if t["user"]), "")
    # 1 if the dictated number arrived inside the first turn (speech-to-text may drop a digit).
    summary["number_in_first_turn"] = int(len(normalize_digits(first)) >= 5)
    summary["stop_delay"] = delays[0] if delays else None
    for name in METRICS:
        values = [t["metrics"][name] for t in turns if name in t["metrics"]]
        summary[name] = sum(values) / len(values) if values else None
    return summary
