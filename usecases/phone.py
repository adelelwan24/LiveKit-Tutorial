"""Phone agent: keypad input (DTMF), call transfer and hang-up. See docs/10-phone-sip.md.

    uv run python usecases/phone.py --stack local console        # simulate, no phone
    uv run python usecases/phone.py --stack cloud dev            # answer real calls
"""

import _path  # noqa: F401

import os

from livekit import api, rtc
from livekit.agents import Agent, RunContext, ToolError, function_tool, get_job_context

from common.lab import Variant, make_server, run

LANGUAGE = {"en": "Reply in English.", "ar": "أجب باللغة العربية فقط."}
GREETING = {
    "en": "Hello, how can I help? You can also key in your account number, then press hash.",
    "ar": "مرحباً، كيف أساعدك؟ يمكنك أيضاً إدخال رقم حسابك ثم الضغط على زر المربع.",
}


class KeypadBuffer:
    """Collects keypad presses until '#'. '*' starts over."""

    def __init__(self) -> None:
        self.digits = ""

    def press(self, key: str) -> str | None:
        if key == "*":
            self.digits = ""
        elif key == "#":
            done, self.digits = self.digits, ""
            return done or None
        elif key.isdigit():
            self.digits += key
        return None


def sip_participant(room: rtc.Room) -> rtc.RemoteParticipant | None:
    kind = rtc.ParticipantKind.PARTICIPANT_KIND_SIP
    return next((p for p in room.remote_participants.values() if p.kind == kind), None)


class PhoneAgent(Agent):
    def __init__(self, lang: str = "en", *, greet: bool = True) -> None:
        super().__init__(
            instructions=(
                f"You answer phone calls. {LANGUAGE[lang]} Speak in one short sentence: phone "
                "audio is narrow and long answers are hard to follow. Read numbers back digit "
                "by digit. Transfer to a person when asked. End the call once the caller says "
                "goodbye."
            )
        )
        self.lang, self.greet = lang, greet

    async def on_enter(self) -> None:
        if self.greet:
            self.session.say(GREETING[self.lang])

    @function_tool()
    async def transfer_to_human(self, context: RunContext) -> str:
        """Transfer the caller to a human operator."""
        # The destination comes from configuration, never from the model or the caller:
        # a transfer to an arbitrary number can be used to run up call charges.
        target = os.getenv("TRANSFER_TO")
        job = get_job_context()
        caller = sip_participant(job.room)
        if not target or caller is None:
            raise ToolError("Transfer is not available. Apologize and offer to take a message.")
        context.disallow_interruptions()
        await context.session.say(
            "Transferring you now." if self.lang == "en" else "سأحولك الآن.",
            allow_interruptions=False,
        )
        await job.api.sip.transfer_sip_participant(
            api.TransferSIPParticipantRequest(
                room_name=job.room.name,
                participant_identity=caller.identity,
                transfer_to=target,  # e.g. tel:+15105550100
            )
        )
        return "Transferred."

    @function_tool()
    async def end_call(self, context: RunContext) -> None:
        """Hang up, after the caller has said goodbye."""
        await context.wait_for_playout()
        job = get_job_context()
        # Deleting the room disconnects the caller.
        await job.api.room.delete_room(api.DeleteRoomRequest(room=job.room.name))


def listen_for_keypad(ctx, session, lang: str) -> None:
    keypad = KeypadBuffer()

    @ctx.room.on("sip_dtmf_received")
    def _on_dtmf(event: rtc.SipDTMF) -> None:
        entered = keypad.press(event.digit)
        if entered:
            session.interrupt()
            prefix = "I typed this number: " if lang == "en" else "أدخلت هذا الرقم: "
            session.generate_reply(user_input=prefix + " ".join(entered))


VARIANTS = {
    "default": Variant(
        "Firmer VAD and barge-in for line noise.",
        turn={"interruption": {"min_duration": 0.6}},
        vad={"activation_threshold": 0.6},
    ),
    "sdk-defaults": Variant("Untuned, for comparison."),
}

server = make_server("phone", VARIANTS, create_agent=PhoneAgent, on_start=listen_for_keypad)
create_agent = PhoneAgent

if __name__ == "__main__":
    run(server)
