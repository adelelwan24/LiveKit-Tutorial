"""Offline tests: no network, no models, no microphone."""

import json

import pytest

from common import config, tracing
from common.config import Settings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("AGENT_STACK", "AGENT_LANG"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)


def test_flags_are_consumed_so_the_livekit_cli_never_sees_them(monkeypatch):
    argv = ["lab.py", "--stack", "cloud", "--lang=ar", "console"]
    settings = config.load_settings(argv)
    assert settings == Settings("cloud", "ar")
    assert argv == ["lab.py", "console"]


def test_defaults_and_invalid_values(monkeypatch):
    assert config.load_settings(["lab.py"]) == Settings("local", "en")
    with pytest.raises(ValueError):
        config.load_settings(["lab.py", "--lang", "fr"])


@pytest.mark.parametrize("stack,mode", [("cloud", "adaptive"), ("local", "vad")])
def test_interruption_mode_per_stack(stack, mode):
    options = config.turn_handling(Settings(stack, "en"), {"turn_detection": "vad"})
    assert options["interruption"]["mode"] == mode


def test_overrides_merge_one_level_deep():
    options = config.turn_handling(
        Settings("local", "en"),
        {"turn_detection": "vad", "interruption": {"min_words": 2}},
    )
    assert options["interruption"] == {"mode": "vad", "min_words": 2}
    assert options["turn_detection"] == "vad"


def test_tracer_writes_jsonl_with_arabic_text(tmp_path):
    tracer = tracing.Tracer("test", echo=False, directory=tmp_path)
    tracer.record("message", role="user", text="مرحباً")
    tracer.close()
    entry = json.loads(tracer.path.read_text(encoding="utf-8"))
    assert entry["type"] == "message" and entry["text"] == "مرحباً"


def test_turn_formatting_handles_missing_metrics():
    assert "+-" in tracing.format_user_turn("hi", {})
    line = tracing.format_agent_turn("hello", {"e2e_latency": 1.234}, interrupted=True)
    assert "1234ms" in line and "INTERRUPTED" in line


def test_whisper_input_is_resampled_to_16k_mono_float():
    from livekit import rtc

    from common.plugins.local_whisper import to_whisper_audio

    frame = rtc.AudioFrame(bytes(48000 * 2 * 2), 48000, 2, 48000)  # 1 s, stereo
    audio = to_whisper_audio([frame])
    assert audio.dtype == "float32" and abs(len(audio) - 16000) < 200


def test_local_llm_uses_the_hosted_api_when_a_key_is_set(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_MODEL", "vendor/model")
    llm = config.build_llm(Settings("local", "en"))
    assert llm.model == "vendor/model"
