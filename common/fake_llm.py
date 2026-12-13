"""A stand-in LLM, so labs run without Ollama or Cloud and give repeatable timing."""

from __future__ import annotations

import asyncio
import json

from livekit.agents import llm, utils
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS

# Long enough that there is something to interrupt.
FILLER = {
    "en": [
        "Let me tell you a little more about that.",
        "There are several things worth knowing before we continue.",
        "Some of them are simple, and some take a moment to explain.",
        "Please stop me whenever you want to ask something else.",
    ],
    "ar": [
        "دعني أخبرك المزيد عن هذا الموضوع.",
        "هناك عدة أشياء تستحق المعرفة قبل أن نكمل.",
        "بعضها بسيط، وبعضها يحتاج إلى شرح.",
        "يمكنك أن توقفني متى أردت أن تسأل عن شيء آخر.",
    ],
}
PREFIX = {"en": "You said: ", "ar": "لقد قلت: "}


class FakeLLM(llm.LLM):
    """Repeats the transcript, then adds filler sentences after `ttft` seconds."""

    def __init__(self, lang: str = "en", *, ttft: float = 0.3, long: bool = True) -> None:
        super().__init__()
        self.lang, self.ttft, self.long = lang, ttft, long

    @property
    def model(self) -> str:
        return "fake"

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):
        return _FakeStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class _FakeStream(llm.LLMStream):
    async def _run(self) -> None:
        fake: FakeLLM = self._llm
        users = [m for m in self._chat_ctx.messages() if m.role == "user"]
        heard = (users[-1].text_content or "") if users else ""
        sentences = [f"{PREFIX[fake.lang]}{heard.rstrip('.?!؟')}."]
        if fake.long:
            sentences += FILLER[fake.lang]
        request_id = utils.shortuuid("fake_")
        await asyncio.sleep(fake.ttft)
        for sentence in sentences:
            self._event_ch.send_nowait(
                llm.ChatChunk(
                    id=request_id,
                    delta=llm.ChoiceDelta(role="assistant", content=sentence + " "),
                )
            )


class ScriptedLLM(llm.LLM):
    """Plays back a fixed list of replies, for behaviour tests.

    Each reply is a string, or (tool_name, arguments) to call a tool.
    """

    def __init__(self, replies: list) -> None:
        super().__init__()
        self.replies = list(replies)

    @property
    def model(self) -> str:
        return "scripted"

    def chat(self, *, chat_ctx, tools=None, conn_options=DEFAULT_API_CONNECT_OPTIONS, **kwargs):
        return _ScriptedStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options)


class _ScriptedStream(llm.LLMStream):
    async def _run(self) -> None:
        replies = self._llm.replies
        reply = replies.pop(0) if replies else "Done."
        request_id = utils.shortuuid("scripted_")
        if isinstance(reply, str):
            delta = llm.ChoiceDelta(role="assistant", content=reply)
        else:
            name, arguments = reply
            call = llm.FunctionToolCall(
                name=name, arguments=json.dumps(arguments), call_id=utils.shortuuid("call_")
            )
            delta = llm.ChoiceDelta(role="assistant", tool_calls=[call])
        self._event_ch.send_nowait(llm.ChatChunk(id=request_id, delta=delta))
