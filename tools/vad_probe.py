"""Show where the VAD finds speech in a clip. Instant, no session involved.

    uv run python tools/vad_probe.py pause
    uv run python tools/vad_probe.py pause --min-silence 1.5
    uv run python tools/vad_probe.py --wav my_recording.wav --threshold 0.8
"""

from __future__ import annotations

import _path  # noqa: F401

import argparse
import asyncio

import numpy as np
from livekit import rtc
from livekit.agents import inference
from livekit.agents.vad import VADEventType

from common.config import load_settings
from common.scenarios import RATE, SCENARIOS, load_clip, read_wav


def scenario_audio(name: str, lang: str) -> np.ndarray:
    """The caller's side of a scenario, without the waits for the agent."""
    parts = [
        load_clip(value, lang) if kind == "say" else np.zeros(int(value * RATE), dtype=np.int16)
        for kind, value in SCENARIOS[name].steps
        if kind in ("say", "pause")
    ]
    return np.concatenate(parts)


async def probe(samples: np.ndarray, **options) -> list[tuple[float, float]]:
    """Speech segments as (start, end) in seconds."""
    vad = inference.VAD(model="silero", **options)
    stream = vad.stream()
    samples = np.concatenate([samples, np.zeros(2 * RATE, dtype=np.int16)])
    frame = RATE // 50
    for i in range(0, len(samples) - frame + 1, frame):
        stream.push_frame(rtc.AudioFrame(samples[i : i + frame].tobytes(), RATE, 1, frame))
    stream.end_input()

    segments, start = [], 0.0
    async for event in stream:
        now = event.samples_index / RATE
        if event.type == VADEventType.START_OF_SPEECH:
            start = now - event.speech_duration
        elif event.type == VADEventType.END_OF_SPEECH:
            segments.append((round(start, 2), round(now - event.silence_duration, 2)))
    await stream.aclose()
    return segments


async def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", nargs="?", choices=SCENARIOS)
    parser.add_argument("--wav")
    parser.add_argument("--min-silence", type=float, default=0.25)
    parser.add_argument("--min-speech", type=float, default=0.05)
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()
    if bool(args.scenario) == bool(args.wav):
        parser.error("give a scenario name or --wav")

    samples = read_wav(args.wav) if args.wav else scenario_audio(args.scenario, settings.lang)
    segments = await probe(
        samples,
        min_silence_duration=args.min_silence,
        min_speech_duration=args.min_speech,
        activation_threshold=args.threshold,
    )
    print(f"{len(samples) / RATE:.2f} s of audio, {len(segments)} speech segment(s)")
    for start, end in segments:
        print(f"  {start:6.2f} -> {end:6.2f}   ({end - start:.2f} s)")


if __name__ == "__main__":
    asyncio.run(main())
