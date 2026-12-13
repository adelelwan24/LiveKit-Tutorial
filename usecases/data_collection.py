"""Data collection: dictated phone numbers and emails, validation, then a faster agent.

    uv run python usecases/data_collection.py --stack local console
"""

import _path  # noqa: F401

import re

from livekit.agents import Agent, RunContext, ToolError, function_tool

from common.lab import Variant, make_server, run
from common.text import normalize_digits

LANGUAGE = {"en": "Reply in English.", "ar": "أجب باللغة العربية فقط."}
STYLE = "Your text is read aloud: short sentences, no markdown, lists or emojis."
GREETING = {
    "en": "Hello, I will take your details. What is your full name?",
    "ar": "مرحباً، سأسجل بياناتك. ما اسمك الكامل؟",
}


class CollectAgent(Agent):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(
            instructions=(
                f"You collect a caller's name, phone number and email. {LANGUAGE[lang]} {STYLE} "
                "Ask for one item at a time and save each with its tool as soon as you hear it. "
                "Read the phone number back one digit at a time and ask if it is correct. "
                "When all three are saved and confirmed, call finish."
            )
        )
        self.lang, self.greet = lang, greet
        self.details: dict[str, str] = {}

    async def on_enter(self) -> None:
        if self.greet:
            self.session.say(GREETING[self.lang])

    @function_tool()
    async def save_name(self, context: RunContext, name: str) -> str:
        """Save the caller's full name."""
        self.details["name"] = name.strip()
        return "Saved."

    @function_tool()
    async def save_phone(self, context: RunContext, spoken_number: str) -> str:
        """Save the phone number.

        Args:
            spoken_number: The number exactly as the caller said it, words or digits.
        """
        # The model is not trusted to convert words to digits; code does it.
        digits = normalize_digits(spoken_number)
        if not 7 <= len(digits) <= 15:
            raise ToolError(
                f"Heard {len(digits)} digits ({digits}). Ask the caller to say the whole "
                "number again, one digit at a time."
            )
        self.details["phone"] = digits
        return "Saved. Read back: " + " ".join(digits)

    @function_tool()
    async def save_email(self, context: RunContext, email: str) -> str:
        """Save the email address, written with @ and dots."""
        email = email.strip().lower().replace(" ", "")
        if not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email):
            raise ToolError("Not a valid email. Ask the caller to spell it.")
        self.details["email"] = email
        return "Saved."

    @function_tool()
    async def finish(self, context: RunContext) -> Agent:
        """Call once name, phone and email are saved and confirmed."""
        missing = {"name", "phone", "email"} - self.details.keys()
        if missing:
            raise ToolError(f"Still missing: {', '.join(sorted(missing))}.")
        return WrapUpAgent(self.lang, chat_ctx=self.chat_ctx)


class WrapUpAgent(Agent):
    """Dictation is over, so this agent overrides the patient endpointing."""

    def __init__(self, lang: str, *, chat_ctx=None) -> None:
        super().__init__(
            instructions=f"Thank the caller and answer brief questions. {LANGUAGE[lang]} {STYLE}",
            chat_ctx=chat_ctx,
            turn_handling={"endpointing": {"min_delay": 0.8, "max_delay": 2.5}},
        )

    async def on_enter(self) -> None:
        self.session.generate_reply()


VARIANTS = {
    "default": Variant(
        "Waits up to 6 s while the caller looks something up.",
        turn={"endpointing": {"min_delay": 1.0, "max_delay": 6.0}},
    ),
    "sdk-defaults": Variant("Untuned, for comparison."),
}

server = make_server("data_collection", VARIANTS, create_agent=CollectAgent)
create_agent = CollectAgent

if __name__ == "__main__":
    run(server)
