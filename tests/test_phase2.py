"""Timeline, scenarios, lab variants and dashboard. No network beyond localhost."""

import importlib
import json
import sys

import numpy as np
import pytest
from aiohttp.test_utils import TestClient, TestServer

from common import scenarios, timeline
from common.config import Settings
from common.lab import Variant, select_variant
from common.paths import ROOT
from dashboard.server import make_app

RECORDS = [
    {"t": 0, "type": "meta", "lab": "lab01", "epoch": 1000.0, "room": "r"},
    {"t": 1, "type": "agent_state", "old": "listening", "new": "speaking"},
    {"t": 2, "type": "user_state", "old": "listening", "new": "speaking"},
    {"t": 2.6, "type": "agent_state", "old": "speaking", "new": "listening"},
    {"t": 3, "type": "message", "role": "user", "text": "مرحباً",
     "metrics": {"started_speaking_at": 1002.0, "stopped_speaking_at": 1002.8,
                 "end_of_turn_delay": 0.5}},
    {"t": 5, "type": "message", "role": "assistant", "text": "hi", "interrupted": True,
     "metrics": {"started_speaking_at": 1004.0, "e2e_latency": 1.2}},
]


def test_turns_pair_user_and_agent_with_relative_times():
    (turn,) = timeline.build_turns(RECORDS)
    assert turn["user"]["start"] == 2.0 and turn["agent"]["start"] == 4.0
    assert turn["metrics"] == {"end_of_turn_delay": 0.5, "e2e_latency": 1.2}


def test_summary_counts_and_stop_delay():
    summary = timeline.summarize(RECORDS)
    assert summary["user_turns"] == 1 and summary["interrupted"] == 1
    assert summary["stop_delay"] == pytest.approx(0.6)
    assert summary["llm_node_ttft"] is None


def test_agent_talking_through_a_sound_has_no_stop_delay():
    records = [
        {"t": 1, "type": "agent_state", "new": "speaking"},
        {"t": 2, "type": "user_state", "new": "speaking"},
        {"t": 3, "type": "user_state", "new": "listening"},
        {"t": 9, "type": "agent_state", "new": "listening"},
    ]
    assert timeline.stop_delays(records) == []


def test_half_written_trace_line_is_skipped(tmp_path):
    path = tmp_path / "a.jsonl"
    path.write_text('{"t": 0, "type": "meta"}\n{"t": 1, "ty', encoding="utf-8")
    assert timeline.read_trace(path) == [{"t": 0, "type": "meta"}]


def test_phone_codec_keeps_length_and_loses_high_frequencies():
    t = np.arange(16000) / 16000
    low, high = (np.sin(2 * np.pi * f * t) * 10000 for f in (500, 6000))
    for tone, kept in ((low, True), (high, False)):
        out = scenarios.phone_codec(tone.astype(np.int16)).astype(float)
        assert len(out) == len(tone)
        spectrum = np.abs(np.fft.rfft(out))
        peak_hz = spectrum.argmax()
        assert (abs(peak_hz - 500) < 20) == kept


def test_noise_is_reproducible():
    assert np.array_equal(scenarios.noise("cough"), scenarios.noise("cough"))


def test_every_scenario_step_is_valid():
    for scenario in scenarios.SCENARIOS.values():
        for kind, value in scenario.steps:
            assert kind in ("say", "pause", "wait", "rpc")
            if kind == "say":
                name = value.partition("@")[0]
                assert name in scenarios.NOISES or all(name in c for c in scenarios.CLIPS.values())


@pytest.mark.parametrize("path", sorted((ROOT / "labs").glob("lab*.py")), ids=lambda p: p.stem)
def test_every_lab_has_a_default_variant_valid_on_both_stacks(path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "labs"))
    monkeypatch.setattr(sys, "argv", [str(path)])
    monkeypatch.delenv("AGENT_VARIANT", raising=False)
    variants = importlib.import_module(path.stem).VARIANTS
    for stack in ("local", "cloud"):
        select_variant(variants, "default", Settings(stack, "en"))


def test_cloud_only_variant_is_refused_locally():
    variants = {"a": Variant("x", cloud_only=True)}
    with pytest.raises(ValueError, match="cloud"):
        select_variant(variants, "a", Settings("local", "en"))


async def test_dashboard_serves_runs_and_guards_tokens(tmp_path, monkeypatch):
    (tmp_path / "run.jsonl").write_text(
        "\n".join(json.dumps(r) for r in RECORDS), encoding="utf-8"
    )
    (tmp_path.parent / "secret.jsonl").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("LIVEKIT_URL", "ws://127.0.0.1:7880")
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s" * 32)
    async with TestClient(TestServer(make_app(Settings("local", "en"), tmp_path))) as client:
        runs = await (await client.get("/api/runs")).json()
        assert [r["name"] for r in runs] == ["run.jsonl"]
        detail = await (await client.get("/api/runs/run.jsonl")).json()
        assert detail["summary"]["user_turns"] == 1
        assert (await client.get("/api/runs/..%2Fsecret.jsonl")).status == 404

        ok = await client.post("/api/token", json={})
        assert ok.status == 200 and (await ok.json())["token"]
        # a plain cross-site form post, and a rebound host name, get nothing
        assert (await client.post("/api/token", data="x")).status == 415
        rebound = await client.post("/api/token", json={}, headers={"Host": "evil.example"})
        assert rebound.status == 403


def test_number_must_arrive_in_the_first_turn():
    def user(text):
        return {"t": 1, "type": "message", "role": "user", "text": text, "metrics": {}}

    assert timeline.summarize([user("My number is 555-1234")])["number_in_first_turn"] == 1
    split = [user("My number is"), user("555-1234")]
    assert timeline.summarize(split)["number_in_first_turn"] == 0
