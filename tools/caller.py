"""A scripted caller that joins a LiveKit room and plays a scenario to your agent.

    # terminal 1: livekit-server --dev
    # terminal 2: uv run python labs/lab04_barge_in.py --fake-llm dev
    uv run python tools/caller.py --scenario barge_in

The same scenarios as tools/replay.py, but over WebRTC, through the whole stack.
"""

from __future__ import annotations

import _path  # noqa: F401

import argparse
import asyncio
import os
import sys
import uuid

import numpy as np
from livekit import api, rtc

from common.config import load_settings
from common.paths import TRACES_DIR
from common.scenarios import RATE, SCENARIOS, report, run_scenario
from common.timeline import meta_of, read_trace, summarize

FRAME = RATE // 50  # 20 ms


class Microphone:
    """Publishes a continuous track: queued audio, otherwise silence."""

    def __init__(self) -> None:
        self.source = rtc.AudioSource(RATE, 1, queue_size_ms=100)
        self._pending = np.zeros(0, dtype=np.int16)
        self._drained = asyncio.Event()

    async def play(self, samples: np.ndarray) -> None:
        self._pending = np.concatenate([self._pending, samples])
        self._drained.clear()
        await self._drained.wait()

    async def pump(self) -> None:
        while True:
            chunk, self._pending = self._pending[:FRAME], self._pending[FRAME:]
            if not len(self._pending):
                self._drained.set()
            if len(chunk) < FRAME:
                chunk = np.pad(chunk, (0, FRAME - len(chunk)))
            # capture_frame waits when the queue is full, which paces the loop in real time
            await self.source.capture_frame(rtc.AudioFrame(chunk.tobytes(), RATE, 1, FRAME))


def agent_of(room: rtc.Room) -> rtc.RemoteParticipant | None:
    agent_kind = rtc.ParticipantKind.PARTICIPANT_KIND_AGENT
    return next((p for p in room.remote_participants.values() if p.kind == agent_kind), None)


async def main() -> None:
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", choices=SCENARIOS, required=True)
    args = parser.parse_args()
    scenario = SCENARIOS[args.scenario]

    url, key, secret = (os.getenv(f"LIVEKIT_{n}") for n in ("URL", "API_KEY", "API_SECRET"))
    if not (url and key and secret):
        sys.exit("LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET are not set for this stack.")

    name = f"caller-{uuid.uuid4().hex[:8]}"
    token = (
        api.AccessToken(key, secret)
        .with_identity("caller")
        .with_grants(api.VideoGrants(room_join=True, room=name))
        .to_jwt()
    )
    room = rtc.Room()
    await room.connect(url, token)
    microphone = Microphone()
    pump = asyncio.create_task(microphone.pump())
    try:
        track = rtc.LocalAudioTrack.create_audio_track("microphone", microphone.source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        await room.local_participant.publish_track(track, options)

        def agent_state() -> str:
            agent = agent_of(room)
            return agent.attributes.get("lk.agent.state", "") if agent else ""

        async def rpc(method: str) -> None:
            try:
                await room.local_participant.perform_rpc(
                    destination_identity=agent_of(room).identity, method=method, payload=""
                )
            except rtc.RpcError:
                pass  # only the manual variant registers these methods

        print(f"Room {name}: waiting for the agent")
        for _ in range(600):
            if agent_state() in ("listening", "speaking"):
                break
            await asyncio.sleep(0.1)
        else:
            sys.exit("No agent joined. Is a lab running in dev mode against this server?")
        await asyncio.sleep(1.0)
        # Let a greeting finish first.
        while agent_state() != "listening":
            await asyncio.sleep(0.1)
        await run_scenario(
            scenario, settings.lang, play=microphone.play, agent_state=agent_state, rpc=rpc
        )
    finally:
        pump.cancel()
        await room.disconnect()

    # The agent writes the trace; with a local agent we can read it back.
    await asyncio.sleep(3.0)
    for path in sorted(TRACES_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True):
        records = read_trace(path)
        if meta_of(records).get("room") == name:
            print(report(scenario, summarize(records)))
            print(f"Trace: {path}")
            return
    print("No local trace for this room (the agent may run on another machine).")


if __name__ == "__main__":
    asyncio.run(main())
