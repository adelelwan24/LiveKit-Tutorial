"""Lab 3: deciding that the user has finished. See docs/03-turn-detection.md.

    uv run python tools/replay.py --lab 3 --variant vad --scenario pause
"""

import _path  # noqa: F401

from common.lab import Variant, make_server, run

VARIANTS = {
    "default": Variant("Turn detector model."),
    "vad": Variant("Silence only.", turn={"turn_detection": "vad"}),
    "stt": Variant("The STT's end of speech.", turn={"turn_detection": "stt"}),
    "eager": Variant("Minimum wait 0.3 s.", turn={"endpointing": {"min_delay": 0.3}}),
    "patient": Variant(
        "Waits longer.", turn={"endpointing": {"min_delay": 1.5, "max_delay": 6.0}}
    ),
    "dynamic": Variant(
        "Delay adapts to the caller's pauses.", turn={"endpointing": {"mode": "dynamic"}}
    ),
    "manual": Variant("Push-to-talk.", turn={"turn_detection": "manual"}),
}

server = make_server("lab03", VARIANTS)

if __name__ == "__main__":
    run(server)
