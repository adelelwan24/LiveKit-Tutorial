"""The plain assistant used by the first labs."""

from livekit.agents import Agent

INSTRUCTIONS = {
    "en": (
        "You are a friendly voice assistant. Reply in English, in one or two short "
        "sentences. Your text is read aloud: no markdown, lists or emojis."
    ),
    "ar": (
        "أنت مساعد صوتي ودود. أجب باللغة العربية فقط، بجملة أو جملتين قصيرتين. "
        "سيُقرأ ردك بصوت عالٍ، فلا تستخدم الرموز أو القوائم أو التنسيق."
    ),
}

GREETINGS = {
    "en": "Hello! How can I help you today?",
    "ar": "مرحباً! كيف يمكنني مساعدتك اليوم؟",
}


class Assistant(Agent):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(instructions=INSTRUCTIONS[lang])
        self._greeting = GREETINGS[lang] if greet else None

    async def on_enter(self) -> None:
        if self._greeting:
            self.session.say(self._greeting)
