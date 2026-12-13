"""Local text-to-speech: a minimal LiveKit TTS plugin around Piper.

Piper synthesizes a sentence at a time on the CPU. Because `streaming=False`,
AgentSession wraps it in a `StreamAdapter` that splits the LLM output into
sentences and calls `synthesize()` for each one.
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path

from livekit.agents import APIConnectOptions, tts, utils
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

from ..paths import PIPER_DIR

VOICES = {"en": "en_US-lessac-medium", "ar": "ar_JO-kareem-medium"}


def load_voice(name: str, directory: Path = PIPER_DIR):
    from piper_tts import PiperVoice

    path = directory / f"{name}.onnx"
    if not path.exists():
        raise FileNotFoundError(
            f"Piper voice not found: {path}\nRun: uv run python tools/download_models.py"
        )
    return PiperVoice.load(path)


class PiperTTS(tts.TTS):
    def __init__(self, *, language: str = "en", voice=None) -> None:
        voice = voice or load_voice(VOICES[language])
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=voice.config.sample_rate,
            num_channels=1,
        )
        self._voice = voice
        self._voice_name = VOICES[language]
        self._lock = threading.Lock()  # espeak-ng keeps global state

    @property
    def model(self) -> str:
        return self._voice_name

    @property
    def provider(self) -> str:
        return "local"

    def synthesize(
        self, text: str, *, conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS
    ) -> tts.ChunkedStream:
        return _PiperStream(tts=self, input_text=text, conn_options=conn_options)

    def pcm(self, text: str) -> bytes:
        """Synthesize to raw 16-bit mono PCM (blocking)."""
        with self._lock:
            return b"".join(c.audio_int16_bytes for c in self._voice.synthesize(text))


class _PiperStream(tts.ChunkedStream):
    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        output_emitter.initialize(
            request_id=utils.shortuuid("piper_"),
            sample_rate=self._tts.sample_rate,
            num_channels=1,
            mime_type="audio/pcm",
        )
        output_emitter.push(await asyncio.to_thread(self._tts.pcm, self.input_text))
        output_emitter.flush()
