"""Lab 4: interrupting the agent. See docs/04-barge-in.md.

    uv run python tools/replay.py --lab 4 --variant strict --scenario barge_in --fake-llm
"""

import _path  # noqa: F401

from common.lab import Variant, make_server, run

VARIANTS = {
    "default": Variant("Cloud: adaptive. Local: VAD."),
    "vad": Variant("VAD-based barge-in.", turn={"interruption": {"mode": "vad"}}),
    "adaptive": Variant(
        "ML model tells backchannels from interruptions.",
        turn={"interruption": {"mode": "adaptive"}},
        cloud_only=True,
    ),
    "off": Variant("Cannot be interrupted.", turn={"interruption": {"enabled": False}}),
    "sensitive": Variant(
        "0.2 s of speech interrupts.", turn={"interruption": {"min_duration": 0.2}}
    ),
    "strict": Variant("Needs 1.2 s of speech.", turn={"interruption": {"min_duration": 1.2}}),
    "no-warmup": Variant(
        "Keeps the words of interruptions in the first 3 s.",
        session={"aec_warmup_duration": None},
    ),
    "min-words": Variant("Needs 3 transcribed words.", turn={"interruption": {"min_words": 3}}),
    "no-resume": Variant(
        "Never resumes after a false interruption.",
        turn={"interruption": {"resume_false_interruption": False}},
    ),
}

server = make_server("lab04", VARIANTS)

if __name__ == "__main__":
    run(server)
