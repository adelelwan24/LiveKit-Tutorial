"""Lab 5: preemptive generation and the latency budget. See docs/05-latency.md.

    uv run python tools/replay.py --lab 5 --variant no-preemptive --scenario question --fake-llm
"""

import _path  # noqa: F401

from common.lab import Variant, make_server, run

# fake_ttft=0.8 imitates a slow LLM, which is what makes the difference visible.
VARIANTS = {
    "default": Variant("LLM starts early, TTS waits for the turn to end.", fake_ttft=0.8),
    "no-preemptive": Variant(
        "Nothing starts before the turn ends.",
        turn={"preemptive_generation": {"enabled": False}},
        fake_ttft=0.8,
    ),
    "preemptive-tts": Variant(
        "TTS also starts early.",
        turn={"preemptive_generation": {"preemptive_tts": True}},
        fake_ttft=0.8,
    ),
}

server = make_server("lab05", VARIANTS)

if __name__ == "__main__":
    run(server)
