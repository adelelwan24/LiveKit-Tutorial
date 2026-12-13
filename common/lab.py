"""Shared lab runner. A lab is a set of named variants of the turn handling.

    uv run python labs/lab03_turn_detection.py --variant vad console

`--variant` / AGENT_VARIANT picks the variant, `--fake-llm` / AGENT_FAKE_LLM=1
replaces the LLM. `--list` prints the variants.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

from livekit import rtc
from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli, inference

from .agent import Assistant
from .config import Settings, _pop_flag, build_session, load_models, load_settings
from .fake_llm import FakeLLM
from .tracing import Tracer


@dataclass(frozen=True)
class Variant:
    help: str
    turn: dict[str, Any] = field(default_factory=dict)  # merged into turn_handling
    vad: dict[str, Any] = field(default_factory=dict)  # inference.VAD arguments
    session: dict[str, Any] = field(default_factory=dict)  # AgentSession arguments
    fake_ttft: float = 0.3  # only with --fake-llm
    cloud_only: bool = False


def select_variant(variants: dict[str, Variant], name: str, settings: Settings) -> Variant:
    if name not in variants:
        raise ValueError(f"unknown variant {name!r}; choose from {', '.join(variants)}")
    variant = variants[name]
    if variant.cloud_only and not settings.is_cloud:
        raise ValueError(f"variant {name!r} needs --stack cloud")
    return variant


def make_session(
    settings: Settings, variant: Variant, models: dict[str, Any], *, fake_llm: bool
) -> AgentSession:
    components: dict[str, Any] = dict(variant.session)
    if variant.vad:
        components["vad"] = inference.VAD(model="silero", **variant.vad)
    if fake_llm:
        components["llm"] = FakeLLM(settings.lang, ttft=variant.fake_ttft)
    return build_session(settings, models=models, turn_overrides=variant.turn, **components)


def push_to_talk(session: AgentSession) -> dict[str, Any]:
    """Handlers for manual turn detection."""

    def start_turn() -> None:
        session.interrupt()
        session.clear_user_turn()
        session.input.set_audio_enabled(True)

    def end_turn() -> None:
        session.input.set_audio_enabled(False)
        session.commit_user_turn()

    return {"start_turn": start_turn, "end_turn": end_turn}


def start_trace(
    session: AgentSession, settings: Settings, lab: str, variant: str, **meta: Any
) -> Tracer:
    tracer = Tracer(f"{lab}-{settings.stack}-{settings.lang}-{variant}")
    tracer.record(
        "meta",
        lab=lab,
        variant=variant,
        stack=settings.stack,
        lang=settings.lang,
        epoch=tracer.start,
        **meta,
    )
    tracer.attach(session)
    tracer.attach_components(session.stt, session.llm, session.tts, session.turn_detection)
    return tracer


def make_server(
    lab: str,
    variants: dict[str, Variant],
    *,
    create_agent: Callable[..., Any] = Assistant,
    on_start: Callable[[JobContext, AgentSession, str], None] | None = None,
) -> AgentServer:
    """`create_agent(lang, greet=...)` builds the agent; `on_start(ctx, session, lang)`
    adds room-level behaviour once the session runs."""
    if "--list" in sys.argv:
        for name, v in variants.items():
            print(f"  {name:16} {v.help}{'  (cloud only)' if v.cloud_only else ''}")
        raise SystemExit(0)
    value = _pop_flag(sys.argv, "--variant")
    if value:
        os.environ["AGENT_VARIANT"] = value
    if "--fake-llm" in sys.argv:
        sys.argv.remove("--fake-llm")
        os.environ["AGENT_FAKE_LLM"] = "1"

    settings = load_settings()
    name = os.getenv("AGENT_VARIANT", "default")
    variant = select_variant(variants, name, settings)
    fake = os.getenv("AGENT_FAKE_LLM") == "1"
    options: dict[str, Any] = {"initialize_process_timeout": 60.0}
    if not settings.is_cloud:
        # Each idle process loads its own Whisper onto the GPU; the default is one per core.
        options["num_idle_processes"] = 1
    server = AgentServer(**options)

    def prewarm(proc: JobProcess) -> None:
        proc.userdata["models"] = load_models(settings)

    server.setup_fnc = prewarm

    @server.rtc_session()
    async def entrypoint(ctx: JobContext) -> None:
        session = make_session(settings, variant, ctx.proc.userdata["models"], fake_llm=fake)
        tracer = start_trace(session, settings, lab, name, room=ctx.room.name)

        async def _close() -> None:
            tracer.close()
            print(f"Trace saved to {tracer.path}")

        ctx.add_shutdown_callback(_close)

        manual = variant.turn.get("turn_detection") == "manual"
        record = {} if settings.is_cloud else {"record": False}
        await session.start(
            create_agent(settings.lang, greet=not manual), room=ctx.room, **record
        )
        if on_start:
            on_start(ctx, session, settings.lang)
        if manual:
            session.input.set_audio_enabled(False)
            for method, handler in push_to_talk(session).items():

                async def _rpc(data: rtc.RpcInvocationData, handler=handler) -> str:
                    handler()
                    return "ok"

                ctx.room.local_participant.register_rpc_method(method, _rpc)

    return server


def run(server: AgentServer) -> None:
    cli.run_app(server)
