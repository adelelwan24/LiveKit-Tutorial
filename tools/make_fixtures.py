"""Synthesize the caller's audio clips ahead of time (scenarios also do it on demand).

    uv run python tools/make_fixtures.py

To use your own voice, record 16-bit WAV files with the same names into
fixtures/custom/<lang>/. They take precedence over the synthesized ones.
"""

from __future__ import annotations

import _path  # noqa: F401

from common.scenarios import CLIPS, FIXTURES, RATE, load_clip

if __name__ == "__main__":
    for lang, clips in CLIPS.items():
        for name, text in clips.items():
            samples = load_clip(name, lang)
            custom = (FIXTURES / "custom" / lang / f"{name}.wav").exists()
            source = "your recording" if custom else "synthesized"
            print(f"{lang}/{name:14} {len(samples) / RATE:5.2f} s  {source:15} {text}")
