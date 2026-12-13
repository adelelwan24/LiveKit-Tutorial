"""Lab 7: changing what happens inside a turn. See docs/07-customization.md.

    uv run python tools/replay.py --lab 7 --scenario question --fake-llm
    uv run python tools/replay.py --lab 7 --say "What is your SIP API?" --fake-llm
"""

import _path  # noqa: F401

import logging
from collections.abc import AsyncIterable
from datetime import datetime

from livekit.agents import Agent, ModelSettings, llm
from livekit.agents.tokenize.utils import replace_words

from common.agent import Assistant
from common.lab import Variant, make_server, run

logger = logging.getLogger("tutorial.lab07")

# How the text-to-speech engine should pronounce words it reads badly.
PRONUNCIATION = {
    "en": {"SIP": "sip", "API": "A P I", "LiveKit": "live kit"},
    "ar": {"API": "إيه بي آي", "LiveKit": "لايف كيت"},
}


class CustomAssistant(Assistant):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(lang, greet=greet)
        self.lang = lang

    # Hook: runs after the turn ends, before the LLM. The place to add fresh context.
    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        turn_ctx.add_message(
            role="system", content=f"The local time is {datetime.now():%H:%M}."
        )

    # Node: between the LLM and the TTS. Changes the audio, not the chat history.
    def tts_node(self, text: AsyncIterable[str], model_settings: ModelSettings):
        spoken = replace_words(text=text, replacements=PRONUNCIATION[self.lang])
        return Agent.default.tts_node(self, self._log(spoken), model_settings)

    async def _log(self, text: AsyncIterable[str]) -> AsyncIterable[str]:
        parts = []
        async for part in text:
            parts.append(part)
            yield part
        logger.warning("TTS was asked to say: %s", "".join(parts))


VARIANTS = {"default": Variant("Pronunciation fixes and per-turn context.")}

server = make_server("lab07", VARIANTS, create_agent=CustomAssistant)
create_agent = CustomAssistant

if __name__ == "__main__":
    run(server)
