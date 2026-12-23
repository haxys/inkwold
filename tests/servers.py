"""Running the real service in tests, and talking to it through real connections."""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from websockets.asyncio.client import ClientConnection, connect

from engine.game import Game
from engine.replay import Recorder
from engine.server.host import Host, HostOptions
from engine.server.telnet import start_terminal
from engine.server.web import create_app
from tests.support import BENCH, bench_game


class Player:
    """A WebSocket client that keeps everything it is told."""

    def __init__(self, socket: ClientConnection) -> None:
        self.socket = socket
        self.lines: list[str] = []
        self.view: dict[str, Any] = {}
        self.messages: list[dict[str, Any]] = []
        self.token = ""
        self._changed = asyncio.Event()
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        async for payload in self.socket:
            message = json.loads(payload)
            self.messages.append(message)
            self.token = message.get("token", self.token)
            for line in message.get("lines", ()):
                self.lines.append("".join(s["v"] for s in line["spans"]))
            if message["t"] == "view":
                self.view.update(message["parts"])
            self._changed.set()

    async def send(self, **message: Any) -> None:
        await self.socket.send(json.dumps(message))

    async def until(self, ready: Callable[[], Any], timeout: float = 5) -> Any:
        async with asyncio.timeout(timeout):
            while not (result := ready()):
                self._changed.clear()
                await self._changed.wait()
        return result

    async def type(self, text: str, expect: str, timeout: float = 5) -> str:
        """Type a line and wait until something containing ``expect`` arrives."""
        start = len(self.lines)
        await self.send(t="line", text=text)
        try:
            return str(
                await self.until(
                    lambda: next((x for x in self.lines[start:] if expect in x), None), timeout
                )
            )
        except TimeoutError:
            raise AssertionError(f"{text!r}: no {expect!r} in {self.lines[start:]}") from None

    async def message(self, kind: str) -> dict[str, Any]:
        found = await self.until(lambda: next((m for m in self.messages if m["t"] == kind), None))
        assert isinstance(found, dict)
        return found

    async def close(self) -> None:
        await self.socket.close()
        await asyncio.gather(self._reader, return_exceptions=True)


class Service:
    def __init__(self, host: Host, port: int, terminal: int) -> None:
        self.host, self.port, self.terminal = host, port, terminal
        self.players: list[Player] = []

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def connect(self, **headers: str) -> Player:
        player = Player(
            await connect(f"ws://127.0.0.1:{self.port}/play", additional_headers=headers)
        )
        self.players.append(player)
        return player

    async def join(self, name: str, *grants: str, password: str = "") -> Player:
        player = await self.connect()
        await player.send(t="start", name=name, password=password)
        await player.message("joined")
        if grants:
            account = self.host.store.account(name)
            assert account is not None
            self.host.set_grants(account, list(grants))
        return player


@asynccontextmanager
async def service(
    data: Path, game: Game | None = None, speed: float = 1.0, recorder: Recorder | None = None
) -> AsyncIterator[Service]:
    """The whole service on free ports. Content is copied so tests may edit it."""
    if game is None:
        content = data / "content"
        if not content.exists():
            shutil.copytree(BENCH, content)
        game = bench_game(content)
    host = Host(game, HostOptions(data / "var", speed=speed), recorder)
    config = uvicorn.Config(
        create_app(host), port=0, log_config=None, ws="websockets-sansio", lifespan="on"
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
        if task.done():
            task.result()
    terminal = await start_terminal(host, "127.0.0.1", 0)
    port = server.servers[0].sockets[0].getsockname()[1]
    running = Service(host, port, terminal.sockets[0].getsockname()[1])
    try:
        yield running
    finally:
        for player in running.players:
            await player.close()
        terminal.close()
        server.should_exit = True
        await task
