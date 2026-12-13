"""The two stack profiles. Every lab builds its AgentSession through this module,
so `cloud` and `local` differ only here.

Choose with flags (`--stack local --lang ar`) or with AGENT_STACK / AGENT_LANG.
"""

from __future__ import annotations

import logging
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from dotenv import load_dotenv
from livekit.agents import AgentSession, inference

# Plugins must be registered on the main thread, and `console` runs jobs on another
# one, so this import cannot be deferred into build_llm.
from livekit.plugins import openai

from .paths import ROOT

logger = logging.getLogger("tutorial.config")

STACKS = ("local", "cloud")
LANGUAGES = ("en", "ar")


@dataclass(frozen=True)
class Settings:
    stack: str
    lang: str

    @property
    def is_cloud(self) -> bool:
        return self.stack == "cloud"


def _pop_flag(argv: list[str], flag: str) -> str | None:
    """Remove `--flag value` / `--flag=value` from argv so the LiveKit CLI never sees it."""
    for i, arg in enumerate(argv):
        if arg == flag and i + 1 < len(argv):
            value = argv[i + 1]
            del argv[i : i + 2]
            return value
        if arg.startswith(flag + "="):
            del argv[i]
            return arg.split("=", 1)[1]
    return None


def load_settings(argv: list[str] | None = None) -> Settings:
    argv = sys.argv if argv is None else argv
    # Written back to the environment so that job subprocesses inherit them.
    for flag, var in (("--stack", "AGENT_STACK"), ("--lang", "AGENT_LANG")):
        value = _pop_flag(argv, flag)
        if value:
            os.environ[var] = value

    stack = os.getenv("AGENT_STACK", "local")
    if stack not in STACKS:
        raise ValueError(f"stack must be one of {STACKS}, got {stack!r}")

    # Each stack has its own env file so their LIVEKIT_* values never mix.
    load_dotenv(ROOT / (".env.cloud" if stack == "cloud" else ".env.selfhost"))
    load_dotenv(ROOT / ".env")

    lang = os.getenv("AGENT_LANG", "en")
    if lang not in LANGUAGES:
        raise ValueError(f"lang must be one of {LANGUAGES}, got {lang!r}")
    return Settings(stack=stack, lang=lang)


def llm_base_url() -> str:
    return os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")


def check_local_llm(timeout: float = 5.0) -> None:
    """Fail early, with a useful message, instead of on the first user turn."""
    url = llm_base_url().rstrip("/") + "/models"
    try:
        urllib.request.urlopen(url, timeout=timeout).close()
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(
            f"No LLM server answers at {url} ({e}). Set LLM_API_KEY for a hosted service or "
            "start Ollama, see docs/setup-local.md."
        ) from e


def turn_handling(settings: Settings, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """The default turn handling of each stack. `overrides` merges one level deep,
    e.g. {"endpointing": {"max_delay": 5.0}} keeps everything else."""
    options: dict[str, Any] = {
        # Endpointing and interruption values not listed here use the SDK defaults.
        # Local Whisper returns the transcript about 0.5 s after speech ends. With the
        # turn detector's default min_delay (0.3 s) a turn can close before it arrives.
        "endpointing": {} if settings.is_cloud else {"min_delay": 0.8},
        "interruption": {"mode": "adaptive" if settings.is_cloud else "vad"},
        "preemptive_generation": {"enabled": True},
    }
    for key, value in (overrides or {}).items():
        if isinstance(value, dict) and isinstance(options.get(key), dict):
            options[key] = {**options[key], **value}
        else:
            options[key] = value
    if "turn_detection" not in options:
        options["turn_detection"] = inference.TurnDetector(
            version="v1" if settings.is_cloud else "v1-mini"
        )
    return options


def build_stt(settings: Settings, models: dict[str, Any] | None = None):
    if settings.is_cloud:
        return inference.STT("deepgram/nova-3", language=settings.lang)
    from .plugins.local_whisper import WhisperSTT

    return WhisperSTT(
        model=os.getenv("WHISPER_MODEL", "small"),
        language=settings.lang,
        whisper=(models or {}).get("whisper"),
    )


def build_llm(settings: Settings):
    if settings.is_cloud:
        return inference.LLM(os.getenv("CLOUD_LLM", "google/gemma-4-31b-it"))
    # Any OpenAI-compatible API: a hosted one when there is a key, otherwise Ollama.
    api_key = os.getenv("LLM_API_KEY")
    if api_key:
        model = os.getenv("LLM_MODEL", "google/gemini-3.1-flash-lite")
        return openai.LLM(model=model, base_url=llm_base_url(), api_key=api_key)
    check_local_llm()
    return openai.LLM.with_ollama(
        model=os.getenv("LLM_MODEL") or os.getenv("OLLAMA_MODEL", "qwen2.5:3b"),
        base_url=llm_base_url(),
    )


def build_tts(settings: Settings, models: dict[str, Any] | None = None):
    if settings.is_cloud:
        return inference.TTS(
            "cartesia/sonic-3.5",
            voice=os.getenv("CLOUD_TTS_VOICE", "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"),
            language=settings.lang,
        )
    from .plugins.local_piper import PiperTTS

    return PiperTTS(language=settings.lang, voice=(models or {}).get("piper"))


def load_models(settings: Settings) -> dict[str, Any]:
    """Slow loading, done once per process (the server's prewarm step)."""
    models: dict[str, Any] = {"vad": inference.VAD(model="silero")}
    if not settings.is_cloud:
        from .plugins.local_piper import VOICES, load_voice
        from .plugins.local_whisper import load_whisper

        models["whisper"] = load_whisper(
            os.getenv("WHISPER_MODEL", "small"), os.getenv("WHISPER_DEVICE", "auto")
        )
        models["piper"] = load_voice(VOICES[settings.lang])
    return models


def build_session(
    settings: Settings,
    *,
    models: dict[str, Any] | None = None,
    turn_overrides: dict[str, Any] | None = None,
    **components: Any,
) -> AgentSession:
    """`components` replaces any of stt / llm / tts / vad, or adds AgentSession options."""
    models = models or {}
    kwargs: dict[str, Any] = {
        "turn_handling": turn_handling(settings, turn_overrides),
        **components,
    }
    if "stt" not in kwargs:
        kwargs["stt"] = build_stt(settings, models)
    if "llm" not in kwargs:
        kwargs["llm"] = build_llm(settings)
    if "tts" not in kwargs:
        kwargs["tts"] = build_tts(settings, models)
    if "vad" not in kwargs:
        kwargs["vad"] = models.get("vad") or inference.VAD(model="silero")
    return AgentSession(**kwargs)
