"""Local dashboard: talk to the agent in the browser and see each turn's timeline.

    uv run python dashboard/server.py --stack local      # http://127.0.0.1:8765

It listens on 127.0.0.1 only: it hands out room tokens signed with your API secret.
"""

from __future__ import annotations

import argparse
import datetime
import os
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from aiohttp import web
from livekit import api

from common.config import Settings, load_settings
from common.paths import TRACES_DIR
from common.timeline import build_turns, events_of, meta_of, read_trace, summarize

ALLOWED_HOSTS = ("127.0.0.1", "localhost")
SETTINGS = web.AppKey("settings", Settings)
TRACES = web.AppKey("traces", Path)


@web.middleware
async def local_only(request: web.Request, handler):
    # Rejects DNS-rebinding: a foreign page reaching this server under its own host name.
    if request.host.rsplit(":", 1)[0] not in ALLOWED_HOSTS:
        raise web.HTTPForbidden(text="local access only")
    return await handler(request)


async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(HERE / "index.html")


async def runs(request: web.Request) -> web.Response:
    paths = sorted(
        request.app[TRACES].glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    result = []
    for path in paths[:150]:
        records = read_trace(path)
        result.append(
            {
                "name": path.name,
                "mtime": path.stat().st_mtime,
                "meta": meta_of(records),
                "turns": sum(1 for r in records if r["type"] == "message" and r["role"] == "user"),
            }
        )
    return web.json_response(result)


async def run_detail(request: web.Request) -> web.Response:
    directory = request.app[TRACES]
    path = directory / request.match_info["name"]
    if path.parent != directory or path.suffix != ".jsonl" or not path.is_file():
        raise web.HTTPNotFound()
    records = read_trace(path)
    return web.json_response(
        {
            "name": path.name,
            "meta": meta_of(records),
            "summary": summarize(records),
            "turns": build_turns(records),
            "events": events_of(records),
        }
    )


async def token(request: web.Request) -> web.Response:
    # Requiring JSON forces a CORS preflight on cross-origin callers, which we never allow.
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    url, key, secret = (os.getenv(f"LIVEKIT_{n}") for n in ("URL", "API_KEY", "API_SECRET"))
    if not (url and key and secret):
        name = ".env.cloud" if request.app[SETTINGS].is_cloud else ".env.selfhost"
        return web.json_response({"error": f"LIVEKIT_* values missing in {name}"}, status=500)
    room = f"tutorial-{uuid.uuid4().hex[:8]}"
    jwt = (
        api.AccessToken(key, secret)
        .with_identity("browser")
        .with_ttl(datetime.timedelta(minutes=30))
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )
    return web.json_response({"url": url, "token": jwt, "room": room})


async def config(request: web.Request) -> web.Response:
    return web.json_response({"stack": request.app[SETTINGS].stack})


def make_app(settings: Settings, traces: Path = TRACES_DIR) -> web.Application:
    app = web.Application(middlewares=[local_only])
    app[SETTINGS] = settings
    app[TRACES] = traces.resolve()
    app.add_routes(
        [
            web.get("/", index),
            web.get("/api/config", config),
            web.get("/api/runs", runs),
            web.get("/api/runs/{name}", run_detail),
            web.post("/api/token", token),
        ]
    )
    return app


if __name__ == "__main__":
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    print(f"Dashboard ({settings.stack} stack): http://127.0.0.1:{args.port}")
    web.run_app(make_app(settings), host="127.0.0.1", port=args.port, print=None)
