"""Download the local models (Whisper + the two Piper voices).

    uv run python tools/download_models.py
"""

import _path  # noqa: F401

import os

from piper_tts.download_voices import download_voice

from common.paths import PIPER_DIR, WHISPER_DIR
from common.plugins.local_piper import VOICES

if __name__ == "__main__":
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    for name in VOICES.values():
        print(f"Piper voice {name} -> {PIPER_DIR}")
        download_voice(name, PIPER_DIR)

    from faster_whisper import download_model

    model = os.getenv("WHISPER_MODEL", "small")
    print(f"Whisper '{model}' -> {WHISPER_DIR}")
    download_model(model, cache_dir=str(WHISPER_DIR))
    print("Done.")
