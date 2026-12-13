"""Tutor / interviewer: long thinking pauses, and "mm-hmm" must not cut the agent off.

    uv run python usecases/tutor.py --stack local console
"""

import _path  # noqa: F401

from livekit.agents import Agent, StopResponse

from common.lab import Variant, make_server, run
from common.text import is_backchannel

INSTRUCTIONS = {
    "en": (
        "You are a patient tutor. Ask one question at a time and wait for the answer. "
        "Give a short, encouraging reaction, then the next question. Reply in English. "
        "Your text is read aloud: no markdown, lists or emojis."
    ),
    "ar": (
        "أنت معلم صبور. اسأل سؤالاً واحداً في كل مرة وانتظر الإجابة. علّق تعليقاً قصيراً ومشجعاً "
        "ثم اطرح السؤال التالي. أجب باللغة العربية فقط. سيُقرأ ردك بصوت عالٍ، فلا تستخدم التنسيق."
    ),
}
GREETING = {
    "en": "Hello! Which subject would you like to practise today?",
    "ar": "مرحباً! أي موضوع تريد أن تتدرب عليه اليوم؟",
}


class TutorAgent(Agent):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(instructions=INSTRUCTIONS[lang])
        self.lang, self.greet = lang, greet
        self.said_over_agent = False

    async def on_enter(self) -> None:
        self.session.on("user_state_changed", self._on_user_state)
        if self.greet:
            self.session.say(GREETING[self.lang])

    async def on_exit(self) -> None:
        self.session.off("user_state_changed", self._on_user_state)

    def _on_user_state(self, event) -> None:
        if event.new_state == "speaking":
            self.said_over_agent = self.session.agent_state == "speaking"

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        # "Yes" answering a question is a real turn. "Yes" said while the tutor was
        # still talking is only listening noise: drop it without replying.
        over, self.said_over_agent = self.said_over_agent, False
        if over and is_backchannel(new_message.text_content or "", self.lang):
            raise StopResponse()


VARIANTS = {
    "default": Variant(
        "Waits through pauses; needs two words to interrupt.",
        turn={
            "endpointing": {"min_delay": 1.2, "max_delay": 6.0},
            "interruption": {"min_words": 2},
        },
    ),
    "sdk-defaults": Variant("Untuned, for comparison."),
}

server = make_server("tutor", VARIANTS, create_agent=TutorAgent)
create_agent = TutorAgent

if __name__ == "__main__":
    run(server)
