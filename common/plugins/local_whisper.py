"""Local speech-to-text: a minimal LiveKit STT plugin around faster-whisper.

Whisper is not a streaming model. The plugin only implements `_recognize_impl`
(audio in, final transcript out). Because `streaming=False`, AgentSession wraps it
in a `StreamAdapter`, which uses the VAD to cut the audio into utterances.
Consequence: no interim transcripts, and the transcript arrives only after the
VAD has seen the end of speech.
"""

from __future__ import annotations

import asyncio
import logging
import threading

import numpy as np
from livekit import rtc
from livekit.agents import APIConnectOptions, stt, utils
from livekit.agents.language import LanguageCode
from livekit.agents.types import NOT_GIVEN, NotGivenOr

from ..paths import WHISPER_DIR

logger = logging.getLogger("tutorial.whisper")


def to_whisper_audio(buffer: utils.AudioBuffer) -> np.ndarray:
    """16 kHz mono float32, which Whisper takes directly (no audio decoder needed)."""
    frame = rtc.combine_audio_frames(buffer)
    if frame.sample_rate != 16000:
        resampler = rtc.AudioResampler(
            frame.sample_rate, 16000, num_channels=frame.num_channels
        )
        frame = rtc.combine_audio_frames([*resampler.push(frame), *resampler.flush()])
    samples = np.frombuffer(frame.data, dtype=np.int16).astype(np.float32) / 32768.0
    return samples.reshape(-1, frame.num_channels).mean(axis=1)


def load_whisper(model: str, device: str = "auto"):
    """Load a faster-whisper model, falling back to CPU if the GPU cannot be used."""
    import ctranslate2
    from faster_whisper import WhisperModel

    if device == "auto":
        device = "cuda" if ctranslate2.get_cuda_device_count() else "cpu"

    def build(dev: str):
        compute = "int8_float16" if dev == "cuda" else "int8"
        m = WhisperModel(model, device=dev, compute_type=compute, download_root=str(WHISPER_DIR))
        # Missing CUDA libraries only fail at inference time, so run one pass now.
        list(m.transcribe(np.zeros(16000, dtype=np.float32), language="en")[0])
        return m

    try:
        loaded = build(device)
    except Exception as e:
        if device == "cpu":
            raise
        logger.warning("Whisper cannot use the GPU (%s); falling back to CPU", e)
        device = "cpu"
        loaded = build(device)
    logger.info("Whisper '%s' loaded on %s", model, device)
    return loaded


class WhisperSTT(stt.STT):
    def __init__(self, *, model: str = "small", language: str = "en", whisper=None) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        self._model_name = model
        self._language = language
        self._whisper = whisper or load_whisper(model)
        self._lock = threading.Lock()  # one transcription at a time on the model

    @property
    def model(self) -> str:
        return f"faster-whisper-{self._model_name}"

    @property
    def provider(self) -> str:
        return "local"

    def _transcribe(self, audio: np.ndarray, language: str) -> str:
        with self._lock:
            segments, _ = self._whisper.transcribe(
                audio,
                language=language,
                beam_size=1,
                condition_on_previous_text=False,
                # Drop segments Whisper itself considers non-speech (it hallucinates on noise).
                no_speech_threshold=0.6,
            )
            return " ".join(s.text.strip() for s in segments).strip()

    async def _recognize_impl(
        self,
        buffer: utils.AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions,
    ) -> stt.SpeechEvent:
        lang = language if utils.is_given(language) else self._language
        text = await asyncio.to_thread(self._transcribe, to_whisper_audio(buffer), lang)
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            request_id=utils.shortuuid("whisper_"),
            # The turn detector picks its threshold from this language.
            alternatives=[stt.SpeechData(language=LanguageCode(lang), text=text)],
        )
