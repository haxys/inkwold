"""HTTP and WebSocket access: the browser client, health, and metrics."""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from engine.server.host import IDLE_LOGIN_SECONDS, Host
from engine.server.session import Session

log = logging.getLogger("inkwold.web")

WEB = Path(__file__).parent.parent / "web"
MAX_WAITING = 1_000
MAX_LINES = 200
"""How many lines are gathered into one message while the last is still being sent."""
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self' ws: wss:; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


class SocketClient:
    """Queues messages for one socket so a slow reader never holds up the world."""

    forms = True
    remembers = True

    def __init__(self, socket: WebSocket) -> None:
        self.socket = socket
        self.waiting: deque[dict[str, Any]] = deque()
        self.stirred = asyncio.Event()
        self.closing = False

    def send(self, message: dict[str, Any]) -> None:
        if self.closing:
            return
        last = self.waiting[-1] if self.waiting else None
        if last and last["t"] == message["t"] == "lines" and len(last["lines"]) < MAX_LINES:
            last["lines"].extend(message["lines"])
        else:
            self.waiting.append(message)
        if len(self.waiting) > MAX_WAITING:
            log.warning("client too slow; disconnecting")
            self.waiting.clear()
            self.closing = True
        self.stirred.set()

    def close(self) -> None:
        self.closing = True
        self.stirred.set()

    async def pump(self) -> None:
        while self.waiting or not self.closing:
            while self.waiting:
                message = self.waiting.popleft()
                await self.socket.send_text(json.dumps(message, ensure_ascii=False))
            self.stirred.clear()
            if not self.closing:
                await self.stirred.wait()
        await self.socket.close()


def same_origin(socket: WebSocket) -> bool:
    """Refuse sockets opened by other sites' pages. Non-browser clients send no Origin."""
    origin = socket.headers.get("origin")
    return origin is None or urlsplit(origin).netloc == socket.headers.get("host")


def _address(connection: HTTPConnection) -> str:
    return connection.client.host if connection.client else ""


class Site:
    """What the browser client asks of the server, over HTTP and one WebSocket."""

    def __init__(self, host: Host) -> None:
        self.host = host

    async def index(self, request: Request) -> Response:
        return FileResponse(WEB / "index.html")

    async def health(self, request: Request) -> Response:
        ok = self.host.healthy
        body = {"ok": ok, "tick": self.host.simulation.world.tick}
        return JSONResponse(body, 200 if ok else 503)

    async def metrics(self, request: Request) -> Response:
        if _address(request) not in LOOPBACK:
            return PlainTextResponse("metrics are served to this machine only\n", 403)
        metrics = self.host.metrics
        metrics.counters["errors"] = self.host.recent.errors
        metrics.gauge("players", len(self.host.sessions))
        return PlainTextResponse(metrics.exposition())

    async def plain_theme(self, request: Request) -> Response:
        return Response("", media_type="text/css")

    async def play(self, socket: WebSocket) -> None:
        """One connection from a browser, for as long as it lasts."""
        address = _address(socket)
        if not same_origin(socket):
            await socket.close(1008)
            return
        if not self.host.has_room(address):
            await socket.close(1013)
            return
        await socket.accept()
        client = SocketClient(socket)
        session = Session(self.host, client, address)
        session.greet()
        pump = asyncio.create_task(client.pump())
        try:
            while not client.closing:
                limit = IDLE_LOGIN_SECONDS if session.player is None else None
                await session.receive(await asyncio.wait_for(socket.receive_text(), limit))
        except TimeoutError:
            session.close("Nobody signed in, so the line was closed.")
        except WebSocketDisconnect, RuntimeError, KeyError:
            pass
        finally:
            self.host.depart(session)
            if not client.closing:
                pump.cancel()
            await asyncio.gather(pump, return_exceptions=True)

    @asynccontextmanager
    async def lifespan(self, app: Starlette) -> AsyncIterator[None]:
        """Start and stop the world with the web server."""
        try:
            await self.host.start()
        except Exception as error:
            self.host.failure = repr(error)  # The web server only says that something went wrong.
            raise
        yield
        await self.host.stop()


async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
    response = await call_next(request)
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def create_app(host: Host, manage: bool = True) -> Starlette:
    """The web application. ``manage`` starts and stops the host with it."""
    site = Site(host)
    extra = host.game.content_root.parent / "web"
    themed = (extra / "theme.css").is_file()
    return Starlette(
        routes=[
            Route("/", site.index),
            Route("/health", site.health),
            Route("/metrics", site.metrics),
            WebSocketRoute("/play", site.play),
            Mount("/static", StaticFiles(directory=WEB)),
            Mount("/game", StaticFiles(directory=extra))
            if themed
            else Route("/game/theme.css", site.plain_theme),
        ],
        middleware=[Middleware(BaseHTTPMiddleware, dispatch=protect)],
        lifespan=site.lifespan if manage else None,
    )
