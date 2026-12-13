"""Drive a session with recorded or synthesized audio. No microphone, no room.

    uv run python tools/replay.py --lab 3 --variant vad --scenario pause --fake-llm
    uv run python tools/replay.py --say "My number is" --pause 1.2 --say "five five five"
    uv run python tools/replay.py --wav my_recording.wav

Audio is fed in real time, so the VAD, turn detector and latencies behave as live.
"""

from __future__ import annotations

import _path  # noqa: F401

import argparse
import asyncio
import importlib
import logging
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from livekit import rtc
from livekit.agents.utils import http_context
from livekit.agents.voice import io

from common.agent import Assistant
from common.config import load_models, load_settings
from common.lab import make_session, push_to_talk, select_variant, start_trace
from common.paths import ROOT, TRACES_DIR
from common.scenarios import (
    RATE,
    SCENARIOS,
    Scenario,
    read_wav,
    report,
    run_scenario,
    to_16k,
)
from common.timeline import read_trace, summarize
from compare import table

FRAME = RATE // 50  # 20 ms


class ReplayInput(io.AudioInput):
    """A microphone that plays queued audio and is silent the rest of the time."""

    def __init__(self) -> None:
        super().__init__(label="replay")
        self._pending = np.zeros(0, dtype=np.int16)
        self._next = time.monotonic()
        self.drained = asyncio.Event()

    async def play(self, samples: np.ndarray) -> None:
        self._pending = np.concatenate([self._pending, samples])
        self.drained.clear()
        await self.drained.wait()

    async def __anext__(self) -> rtc.AudioFrame:
        self._next = max(self._next + 0.02, time.monotonic())
        await asyncio.sleep(self._next - time.monotonic())
        chunk, self._pending = self._pending[:FRAME], self._pending[FRAME:]
        if not len(self._pending):
            self.drained.set()
        if len(chunk) < FRAME:
            chunk = np.pad(chunk, (0, FRAME - len(chunk)))
        return rtc.AudioFrame(chunk.tobytes(), RATE, 1, FRAME)


class SilentSpeaker(io.AudioOutput):
    """A speaker that takes as long as a real one, and supports pause/resume."""

    def __init__(self) -> None:
        super().__init__(label="silent", capabilities=io.AudioOutputCapabilities(pause=True))
        self._duration = 0.0
        self._task: asyncio.Task | None = None
        self._flushed = asyncio.Event()
        self._cleared = asyncio.Event()
        self._running = asyncio.Event()
        self._running.set()

    async def capture_frame(self, frame: rtc.AudioFrame) -> None:
        await super().capture_frame(frame)
        self._duration += frame.duration
        if self._task is None or self._task.done():
            self._flushed.clear()
            self._cleared.clear()
            self.on_playback_started(created_at=time.time())
            self._task = asyncio.create_task(self._play())

    async def _play(self) -> None:
        played, last = 0.0, time.monotonic()
        while not self._cleared.is_set():
            if self._flushed.is_set() and played >= self._duration:
                break
            await asyncio.sleep(0.02)
            now = time.monotonic()
            if self._running.is_set():
                played = min(played + now - last, self._duration)
            last = now
        interrupted = self._cleared.is_set()
        self._duration = 0.0
        self.on_playback_finished(playback_position=played, interrupted=interrupted)

    def flush(self) -> None:
        super().flush()
        self._flushed.set()

    def clear_buffer(self) -> None:
        self._cleared.set()
        self._running.set()

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()


USECASES = ("support", "tutor", "data_collection", "phone")


def load_module(lab: int, usecase: str | None):
    directory = ROOT / ("usecases" if usecase else "labs")
    path = directory / f"{usecase}.py" if usecase else next(directory.glob(f"lab{lab:02d}_*.py"))
    sys.path.insert(0, str(directory))
    # Importing builds its server, which reads sys.argv; hide ours from it.
    argv, sys.argv = sys.argv, [str(path)]
    try:
        return importlib.import_module(path.stem)
    finally:
        sys.argv = argv


def custom_clip(kind: str, value: str, lang: str) -> np.ndarray:
    if kind == "--wav":
        return read_wav(value)
    if kind == "--pause":
        return np.zeros(int(float(value) * RATE), dtype=np.int16)
    from common.plugins.local_piper import PiperTTS

    voice = PiperTTS(language=lang)
    return to_16k(np.frombuffer(voice.pcm(value), dtype=np.int16), voice.sample_rate)


async def run_once(
    settings, models, module, lab: str, name: str, variant, args
) -> tuple[Scenario, dict, Path]:
    session = make_session(settings, variant, models, fake_llm=args.fake_llm)
    tracer = start_trace(session, settings, lab, name, scenario=args.scenario or "custom")
    microphone = ReplayInput()
    session.input.audio = microphone
    session.output.audio = SilentSpeaker()
    create_agent = getattr(module, "create_agent", Assistant)
    await session.start(create_agent(settings.lang, greet=False), record=False)
    manual = variant.turn.get("turn_detection") == "manual"
    if manual:
        session.input.set_audio_enabled(False)
    handlers = push_to_talk(session)

    async def rpc(method: str) -> None:
        if manual:  # other turn detection modes keep the microphone open
            handlers[method]()

    scenario = SCENARIOS[args.scenario] if args.scenario else Scenario("custom", (), {})
    try:
        await asyncio.sleep(1.0)
        if args.clips:
            audio = [custom_clip(k, v, settings.lang) for k, v in args.clips]
            await microphone.play(np.concatenate(audio))
        await run_scenario(
            scenario, settings.lang,
            play=microphone.play, agent_state=lambda: session.agent_state, rpc=rpc,
        )
    finally:
        await session.aclose()
        tracer.close()
    return scenario, summarize(tracer.records), tracer.path


def run_isolated(name: str, settings) -> tuple[dict, Path]:
    """Run one variant in its own process and return its summary and trace.

    Variants sharing a process are not measured alike: on the local stack every run
    after the first took about 0.2 s longer to transcribe.
    """
    before = set(TRACES_DIR.glob("*.jsonl"))
    argv = [a for a in sys.argv[1:] if a != "--all-variants"]
    argv += ["--stack", settings.stack, "--lang", settings.lang, "--variant", name]
    subprocess.run([sys.executable, __file__, *argv], check=True)
    (path,) = set(TRACES_DIR.glob("*.jsonl")) - before
    return summarize(read_trace(path)), path


async def main() -> None:
    settings = load_settings()

    class Clip(argparse.Action):
        def __call__(self, parser, ns, value, option_string=None):
            ns.clips = [*ns.clips, (option_string, value)]

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lab", type=int, default=1)
    parser.add_argument("--usecase", choices=USECASES, help="instead of --lab")
    parser.add_argument("--variant", default="default")
    parser.add_argument("--all-variants", action="store_true", help="run each, then compare")
    parser.add_argument("--scenario", choices=SCENARIOS)
    parser.add_argument("--say", action=Clip, dest="clips", default=[])
    parser.add_argument("--wav", action=Clip, dest="clips")
    parser.add_argument("--pause", action=Clip, dest="clips", help="seconds of silence")
    parser.add_argument("--fake-llm", action="store_true", help="repeat the transcript instead")
    args = parser.parse_args()
    if not args.clips and not args.scenario:
        parser.error("give --scenario, or at least one --say or --wav")

    module = load_module(args.lab, args.usecase)
    variants = module.VARIANTS
    lab = args.usecase or f"lab{args.lab:02d}"
    if args.all_variants:
        names = [n for n, v in variants.items() if settings.is_cloud or not v.cloud_only]
    else:
        names = [args.variant]
    chosen = {n: select_variant(variants, n, settings) for n in names}

    if args.all_variants:
        rows = [(name, run_isolated(name, settings)[0]) for name in names]
        print("\n" + table(rows))
        return

    logging.basicConfig(level=logging.WARNING)
    for handler in logging.getLogger().handlers:
        handler.setLevel(logging.WARNING)

    models = load_models(settings)
    (name, variant), = chosen.items()
    print(f"== {lab}, variant {name}")
    scenario, summary, path = await run_once(settings, models, module, lab, name, variant, args)
    if args.scenario:
        print(report(scenario, summary))
    print(f"Trace saved to {path}")


async def run() -> None:
    # Outside a worker job, the Cloud plugins need an HTTP session bound explicitly.
    async with http_context.open():
        await main()


if __name__ == "__main__":
    asyncio.run(run())
