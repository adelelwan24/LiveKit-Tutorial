"""Behaviour of the use-case agents. A scripted LLM makes the tool calls, so these
run offline; they test the agents' code, not how well a real model follows the prompt.
"""

import importlib
import sys

import pytest
from livekit.agents import AgentSession

from common.fake_llm import ScriptedLLM
from common.paths import ROOT
from common.text import is_backchannel, normalize_digits


@pytest.fixture
def usecase(monkeypatch):
    def load(name: str):
        monkeypatch.syspath_prepend(str(ROOT / "usecases"))
        monkeypatch.setattr(sys, "argv", [name])
        monkeypatch.delenv("AGENT_VARIANT", raising=False)
        return importlib.import_module(name)

    return load


@pytest.mark.parametrize(
    "spoken,digits",
    [
        ("five five five, one two three four.", "5551234"),
        ("555-1234", "5551234"),
        ("خمسة خمسة خمسة واحد اثنان ثلاثة أربعة", "5551234"),
        ("صفر وواحد وتسعة", "019"),
        ("٠١٢٣", "0123"),
        ("oh one two", "012"),
        ("call me maybe", ""),
    ],
)
def test_spoken_digits(spoken, digits):
    assert normalize_digits(spoken) == digits


@pytest.mark.parametrize("text", ["mm-hmm.", "MMHUN", "MMHoon.", "Uh huh", "okay", "yeah yeah"])
def test_english_backchannels(text):
    assert is_backchannel(text, "en")


@pytest.mark.parametrize("text", ["تمام.", "أيوه", "آه طيب", "هم"])
def test_arabic_backchannels(text):
    assert is_backchannel(text, "ar")


@pytest.mark.parametrize(
    "text,lang",
    [("wait, stop", "en"), ("yes please cancel it", "en"), ("", "en"), ("لا توقف", "ar")],
)
def test_real_requests_are_not_backchannels(text, lang):
    assert not is_backchannel(text, lang)


async def run_turns(agent, replies, *inputs):
    results = []
    async with ScriptedLLM(replies) as llm, AgentSession(llm=llm) as session:
        await session.start(agent, record=False)
        for text in inputs:
            results.append(await session.run(user_input=text))
        return results, session.current_agent


async def test_support_looks_up_an_order(usecase):
    agent = usecase("support").SupportAgent("en", greet=False)
    (result,), _ = await run_turns(
        agent, [("lookup_order", {"order_number": "1001"}), "It arrives tomorrow."],
        "Where is order 1001?",
    )
    result.expect.next_event().is_function_call(name="lookup_order")
    # The filler "One moment while I check." is spoken before the tool returns.
    result.expect.next_event().is_message(role="assistant")
    output = result.expect.next_event().is_function_call_output(is_error=False)
    assert "shipped" in output.event().item.output


async def test_support_reports_an_unknown_order(usecase):
    agent = usecase("support").SupportAgent("en", greet=False)
    (result,), _ = await run_turns(
        agent, [("lookup_order", {"order_number": "9999"}), "Could you repeat that?"],
        "Order 9999",
    )
    result.expect.next_event().is_function_call(name="lookup_order")
    result.expect.next_event().is_message(role="assistant")
    result.expect.next_event().is_function_call_output(is_error=True)


async def test_collection_rejects_a_short_number_then_saves(usecase):
    agent = usecase("data_collection").CollectAgent("ar", greet=False)
    results, _ = await run_turns(
        agent,
        [
            ("save_phone", {"spoken_number": "خمسة خمسة"}),
            "أعد الرقم من فضلك.",
            ("save_phone", {"spoken_number": "خمسة خمسة خمسة واحد اثنان ثلاثة أربعة"}),
            "تم.",
        ],
        "رقمي خمسة خمسة", "خمسة خمسة خمسة واحد اثنان ثلاثة أربعة",
    )
    results[0].expect.next_event().is_function_call(name="save_phone")
    results[0].expect.next_event().is_function_call_output(is_error=True)
    assert agent.details["phone"] == "5551234"


async def test_collection_hands_off_only_when_complete(usecase):
    module = usecase("data_collection")
    agent = module.CollectAgent("en", greet=False)
    agent.details.update(name="A", phone="5551234", email="a@example.com")
    _, current = await run_turns(agent, [("finish", {}), "Thank you."], "That is all correct.")
    assert isinstance(current, module.WrapUpAgent)


async def test_phone_refuses_transfer_without_a_configured_target(usecase, monkeypatch):
    monkeypatch.delenv("TRANSFER_TO", raising=False)
    module = usecase("phone")
    monkeypatch.setattr(module, "get_job_context", lambda: type("Job", (), {"room": None})())
    monkeypatch.setattr(module, "sip_participant", lambda room: None)
    (result,), _ = await run_turns(
        module.PhoneAgent("en", greet=False),
        [("transfer_to_human", {}), "Sorry, I cannot transfer you."],
        "Let me talk to a person",
    )
    result.expect.next_event().is_function_call(name="transfer_to_human")
    result.expect.next_event().is_function_call_output(is_error=True)


def test_keypad_buffer(usecase):
    keypad = usecase("phone").KeypadBuffer()
    assert [keypad.press(k) for k in "12*34#"] == [None, None, None, None, None, "34"]
    assert keypad.press("#") is None


async def test_tutor_drops_a_backchannel_only_when_said_over_it(usecase):
    from livekit.agents import StopResponse, llm

    agent = usecase("tutor").TutorAgent("en", greet=False)
    message = llm.ChatMessage(role="user", content=["mm-hmm"])
    await agent.on_user_turn_completed(None, message)  # answering while the tutor listens
    agent.said_over_agent = True
    with pytest.raises(StopResponse):
        await agent.on_user_turn_completed(None, message)
