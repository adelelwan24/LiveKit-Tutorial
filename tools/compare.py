"""Compare traces side by side.

    uv run python tools/compare.py traces/a.jsonl traces/b.jsonl
    uv run python tools/compare.py --last 3
"""

from __future__ import annotations

import _path  # noqa: F401

import argparse
import sys
from pathlib import Path

from common.paths import TRACES_DIR
from common.timeline import meta_of, read_trace, summarize

COLUMNS = (
    ("turns", "user_turns"),
    ("interrupted", "interrupted"),
    ("false int.", "false_interruptions"),
    ("stopped after", "stop_delay"),
    ("transcript", "transcription_delay"),
    ("end of turn", "end_of_turn_delay"),
    ("LLM ttft", "llm_node_ttft"),
    ("TTS ttfb", "tts_node_ttfb"),
    ("reply", "e2e_latency"),
)


def cell(value) -> str:
    if value is None:
        return "-"
    return f"{value * 1000:.0f}ms" if isinstance(value, float) else str(value)


def table(rows: list[tuple[str, dict]]) -> str:
    width = max([len(label) for label, _ in rows] + [3])
    lines = [" " * width + "".join(f"{title:>13}" for title, _ in COLUMNS)]
    for label, summary in rows:
        lines.append(f"{label:<{width}}" + "".join(f"{cell(summary[k]):>13}" for _, k in COLUMNS))
    return "\n".join(lines)


def label_of(path: Path, records: list[dict]) -> str:
    meta = meta_of(records)
    if not meta:
        return path.stem
    return f"{meta['lab']} {meta['variant']} {meta['stack']}/{meta['lang']}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("traces", nargs="*", type=Path)
    parser.add_argument("--last", type=int, help="the N newest traces")
    args = parser.parse_args()
    paths = args.traces
    if args.last:
        paths = sorted(TRACES_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)[-args.last :]
    if not paths:
        sys.exit("No traces given.")
    rows = []
    for path in paths:
        records = read_trace(path)
        rows.append((label_of(path, records), summarize(records)))
    print(table(rows))


if __name__ == "__main__":
    main()
