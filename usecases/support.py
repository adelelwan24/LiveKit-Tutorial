"""Customer support: tools, a spoken filler, an uninterruptible action and a handoff.

    uv run python usecases/support.py --stack local console
"""

import _path  # noqa: F401

import asyncio

from livekit.agents import Agent, RunContext, ToolError, function_tool

from common.lab import Variant, make_server, run

ORDERS = {"1001": "shipped, arriving tomorrow", "1002": "being packed", "1003": "delivered"}

LANGUAGE = {
    "en": "Reply in English.",
    "ar": "أجب باللغة العربية فقط.",
}
STYLE = "Your text is read aloud: one or two short sentences, no markdown, lists or emojis."
GREETING = {
    "en": "Hello, you have reached support. How can I help?",
    "ar": "مرحباً، معك خدمة العملاء. كيف يمكنني مساعدتك؟",
}
CHECKING = {"en": "One moment while I check.", "ar": "لحظة من فضلك، سأتحقق."}


class SupportAgent(Agent):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(
            instructions=(
                f"You are a customer support agent for an online shop. {LANGUAGE[lang]} {STYLE} "
                "Use the tools to look up orders and open returns. Never invent order details. "
                "Ask for the order number if you do not have it. Confirm with the caller "
                "before opening a return. Hand billing questions to the billing agent."
            )
        )
        self.lang, self.greet = lang, greet
        self.returns: list[tuple[str, str]] = []

    async def on_enter(self) -> None:
        if self.greet:
            self.session.say(GREETING[self.lang])

    @function_tool()
    async def lookup_order(self, context: RunContext, order_number: str) -> str:
        """Get the status of an order.

        Args:
            order_number: The order number, digits only.
        """
        # Speaks only if the lookup is still running after 0.5 s.
        async with context.with_filler(CHECKING[self.lang], delay=0.5):
            await asyncio.sleep(1.5)  # stands in for a database or API call
        if order_number not in ORDERS:
            raise ToolError(f"No order {order_number}. Ask the caller to repeat the number.")
        return f"Order {order_number} is {ORDERS[order_number]}."

    @function_tool()
    async def open_return(self, context: RunContext, order_number: str, reason: str) -> str:
        """Open a return. Call only after the caller has confirmed.

        Args:
            order_number: The order number, digits only.
            reason: Why the caller is returning it.
        """
        if order_number not in ORDERS:
            raise ToolError(f"No order {order_number}.")
        # Once the return is being written, talking over the agent must not cancel it.
        context.disallow_interruptions()
        self.returns.append((order_number, reason))
        return f"Return opened, reference R-{order_number}."

    @function_tool()
    async def transfer_to_billing(self, context: RunContext) -> Agent:
        """Hand the conversation to the billing agent."""
        return BillingAgent(self.lang, chat_ctx=self.chat_ctx)


class BillingAgent(Agent):
    def __init__(self, lang: str, *, chat_ctx=None) -> None:
        super().__init__(
            instructions=f"You handle billing questions for an online shop. {LANGUAGE[lang]} {STYLE}",
            chat_ctx=chat_ctx,
        )

    async def on_enter(self) -> None:
        self.session.generate_reply()


VARIANTS = {
    "default": Variant(
        "Slightly firmer barge-in than the SDK default.",
        turn={"interruption": {"min_duration": 0.6}},
    ),
    "sdk-defaults": Variant("Untuned, for comparison."),
}

server = make_server("support", VARIANTS, create_agent=SupportAgent)
create_agent = SupportAgent

if __name__ == "__main__":
    run(server)
