"""Scripted callers. The same scenario runs in-process (tools/replay.py) or
through a LiveKit room (tools/caller.py), so two settings can be compared on
identical audio.

Steps:
    ("say", clip)        play a clip
    ("pause", seconds)   stay silent
    ("wait", state)      wait until the agent is "speaking" or "listening"
    ("rpc", method)      push-to-talk: "start_turn" / "end_turn"
"""

from __future__ import annotations

import asyncio
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable

import numpy as np

from .paths import ROOT

RATE = 16000
FIXTURES = ROOT / "fixtures"

CLIPS = {
    "en": {
        "question": "What is the capital of Egypt?",
        "story": "Tell me a story about the pyramids.",
        "phone_start": "My phone number is",
        "phone_digits": "five five five, one two three four.",
        "backchannel": "mm-hmm.",
        "barge_in": "Wait, stop. I have a different question.",
    },
    "ar": {
        "question": "ما هي عاصمة مصر؟",
        "story": "احك لي قصة عن الأهرامات.",
        "phone_start": "رقم هاتفي هو",
        "phone_digits": "خمسة خمسة خمسة واحد اثنان ثلاثة أربعة.",
        "backchannel": "تمام.",
        "barge_in": "لحظة، توقف. عندي سؤال آخر.",
    },
}
NOISES = ("cough", "hiss")


@dataclass(frozen=True)
class Scenario:
    help: str
    steps: tuple[tuple[str, Any], ...]
    expect: dict[str, int]


# The SDK ignores interruptions' words for the first 3 s of the agent's first reply
# (echo-canceller warm-up), so talk over the agent only after that.
_OVER_AGENT = (("say", "story"), ("wait", "speaking"), ("pause", 3.5))

SCENARIOS = {
    "question": Scenario(
        "One plain question.", (("say", "question"),), {"user_turns": 1, "interrupted": 0}
    ),
    "pause": Scenario(
        "A 1.2 s thinking pause in the middle of a sentence.",
        (("say", "phone_start"), ("pause", 1.2), ("say", "phone_digits")),
        {"user_turns": 1, "number_in_first_turn": 1},
    ),
    "long_pause": Scenario(
        "A 3 s pause, like looking something up.",
        (("say", "phone_start"), ("pause", 3.0), ("say", "phone_digits")),
        {"user_turns": 1, "number_in_first_turn": 1},
    ),
    "backchannel": Scenario(
        "'mm-hmm' while the agent talks. It should keep talking.",
        (*_OVER_AGENT, ("say", "backchannel")),
        {"interrupted": 0},
    ),
    "barge_in": Scenario(
        "A real interruption. The agent should stop.",
        (*_OVER_AGENT, ("say", "barge_in")),
        {"interrupted": 1},
    ),
    "early_barge_in": Scenario(
        "An interruption 1 s into the first reply, inside the echo warm-up window.",
        (("say", "story"), ("wait", "speaking"), ("pause", 1.0), ("say", "barge_in")),
        {"interrupted": 1},
    ),
    "cough": Scenario(
        "A short noise burst while the agent talks. It should keep talking.",
        (*_OVER_AGENT, ("say", "cough")),
        {"interrupted": 0, "user_turns": 1},
    ),
    "noise": Scenario(
        "Background hiss with nobody speaking. Nothing should happen.",
        (("say", "hiss"),),
        {"user_turns": 0},
    ),
    "phone_quality": Scenario(
        "The plain question through an 8 kHz telephone codec.",
        (("say", "question@phone"),),
        {"user_turns": 1},
    ),
    "push_to_talk": Scenario(
        "A 2 s pause inside one push-to-talk turn.",
        (
            ("rpc", "start_turn"),
            ("say", "phone_start"),
            ("pause", 2.0),
            ("say", "phone_digits"),
            ("pause", 0.8),
            ("rpc", "end_turn"),
        ),
        {"user_turns": 1, "number_in_first_turn": 1},
    ),
}


def to_16k(samples: np.ndarray, rate: int) -> np.ndarray:
    if rate == RATE:
        return samples
    positions = np.arange(0, len(samples), rate / RATE)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.int16)


def read_wav(path: str | Path) -> np.ndarray:
    with wave.open(str(path), "rb") as f:
        if f.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit WAV is supported")
        samples = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16)
        return to_16k(samples[:: f.getnchannels()], f.getframerate())


def write_wav(path: Path, samples: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(samples.astype(np.int16).tobytes())


def noise(kind: str) -> np.ndarray:
    rng = np.random.default_rng(0)  # the same noise every run
    if kind == "cough":
        t = np.linspace(0, 0.35, int(0.35 * RATE), endpoint=False)
        burst = rng.standard_normal(len(t)) * np.exp(-t * 9) * 9000
        return burst.clip(-32768, 32767).astype(np.int16)
    return (rng.standard_normal(3 * RATE) * 250).astype(np.int16)


def phone_codec(samples: np.ndarray) -> np.ndarray:
    """8 kHz sampling and 8-bit mu-law, roughly what a G.711 phone call keeps."""
    narrow = np.convolve(samples.astype(np.float32), np.ones(2) / 2, mode="same")[::2]
    x = np.clip(narrow / 32768.0, -1, 1)
    encoded = np.round(np.sign(x) * np.log1p(255 * np.abs(x)) / np.log(256) * 127)
    decoded = np.sign(encoded) * np.expm1(np.abs(encoded) / 127 * np.log(256)) / 255
    return to_16k((decoded * 32767).astype(np.int16), 8000)


def load_clip(name: str, lang: str) -> np.ndarray:
    """A recording in fixtures/custom/<lang>/<name>.wav wins over the synthesized one."""
    name, _, effect = name.partition("@")
    if name in NOISES:
        samples = noise(name)
    else:
        custom = FIXTURES / "custom" / lang / f"{name}.wav"
        generated = FIXTURES / "generated" / lang / f"{name}.wav"
        if custom.exists():
            samples = read_wav(custom)
        else:
            if not generated.exists():
                from .plugins.local_piper import PiperTTS

                voice = PiperTTS(language=lang)
                pcm = np.frombuffer(voice.pcm(CLIPS[lang][name]), dtype=np.int16)
                write_wav(generated, to_16k(pcm, voice.sample_rate))
            samples = read_wav(generated)
    return phone_codec(samples) if effect == "phone" else samples


async def run_scenario(
    scenario: Scenario,
    lang: str,
    *,
    play: Callable[[np.ndarray], Awaitable[None]],
    agent_state: Callable[[], str],
    rpc: Callable[[str], Awaitable[None]],
    settle: float = 4.0,
    timeout: float = 60.0,
) -> None:
    """`play` returns when the clip has been sent. Ends once the agent has been
    listening for `settle` seconds."""
    clips = {v: load_clip(v, lang) for k, v in scenario.steps if k == "say"}

    async def wait_for(state: str, quiet: float = 0.0) -> None:
        deadline, since = time.monotonic() + timeout, None
        while time.monotonic() < deadline:
            since = (since or time.monotonic()) if agent_state() == state else None
            if since and time.monotonic() - since >= quiet:
                return
            await asyncio.sleep(0.05)
        print(f"Timed out waiting for the agent to be {state}.")

    for kind, value in scenario.steps:
        if kind == "say":
            await play(clips[value])
        elif kind == "pause":
            await asyncio.sleep(value)
        elif kind == "wait":
            await wait_for(value)
        else:
            await rpc(value)
    await wait_for("listening", quiet=settle)


def report(scenario: Scenario, summary: dict[str, Any]) -> str:
    return "\n".join(
        f"  {'PASS' if summary[name] == want else 'FAIL'}  {name}: "
        f"expected {want}, got {summary[name]}"
        for name, want in scenario.expect.items()
    )
