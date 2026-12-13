"""Lab 2: voice activity detection (Silero). See docs/02-vad.md.

    uv run python tools/replay.py --lab 2 --variant short-silence --scenario pause
"""

import _path  # noqa: F401

from common.lab import Variant, make_server, run

# Defaults: min_speech 0.05, min_silence 0.25, activation_threshold 0.5.
VARIANTS = {
    "default": Variant("SDK defaults."),
    # The turn detector model refuses a VAD silence window under 0.25 s.
    "short-silence": Variant(
        "Ends speech after 0.1 s (turns by VAD).",
        turn={"turn_detection": "vad"},
        vad={"min_silence_duration": 0.1},
    ),
    "long-silence": Variant("Ends speech after 0.8 s.", vad={"min_silence_duration": 0.8}),
    "strict": Variant("Needs louder, clearer speech.", vad={"activation_threshold": 0.85}),
    "long-speech": Variant("Ignores sounds under 0.4 s.", vad={"min_speech_duration": 0.4}),
}

server = make_server("lab02", VARIANTS)

if __name__ == "__main__":
    run(server)
