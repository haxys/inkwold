"""Plain terminal access. Renders the same semantic lines as coloured, wrapped text."""

from __future__ import annotations

import asyncio
import logging
import re
import textwrap
from typing import Any

from engine.server.host import IDLE_LOGIN_SECONDS, Host
from engine.server.session import Session

log = logging.getLogger("inkwold.telnet")

WIDTH = 78
MAX_BYTES = 16_384
IAC, WILL, WONT, DO, DONT, SB, SE = 255, 251, 252, 253, 254, 250, 240
ECHO = 1
STYLES = {
    "ref": "\x1b[36m",
    "cue": "\x1b[4m",
    "cmd": "\x1b[32m",
    "speech": "\x1b[97m",
    "strong": "\x1b[1m",
}
TONES = {"quiet": "\x1b[90m", "warning": "\x1b[33m", "error": "\x1b[31m", "notice": "\x1b[35m"}
RESET = "\x1b[0m"
SPACED = {"place", "story"}


def clean(value: str) -> str:
    """Drop control characters, so no player can send escape codes to another's terminal."""
    return "".join(c for c in value if c.isprintable() or c == " ")


def render(line: dict[str, Any], colour: bool = True) -> str:
    """One semantic line as wrapped terminal text."""
    words: list[tuple[str, str]] = []
    tone = TONES.get(line.get("tone", ""), "")
    for span in line["spans"]:
        style = STYLES.get(span["t"], "") or tone
        words += [(piece, style) for piece in re.findall(r"\S+|\s+", clean(span["v"]))]
    if line["kind"] in ("code", "diff"):
        plain = clean("".join(s["v"] for s in line["spans"]))
        return f"{tone}{plain}{RESET}" if colour and tone else plain
    flat = "".join(piece for piece, _ in words)
    wrapped = textwrap.wrap(flat, WIDTH) or [""]
    body = _paint(wrapped, words) if colour else "\r\n".join(wrapped)
    return ("\r\n" if line.get("tone") in SPACED else "") + body


def _paint(wrapped: list[str], words: list[tuple[str, str]]) -> str:
    """Reapply styles to wrapped lines by walking both in step."""
    styles = [style for piece, style in words for char in piece if not char.isspace()]
    out, position = [], 0
    for row in wrapped:
        current, painted = "", ""
        for char in row:
            if not char.isspace():
                style = styles[position] if position < len(styles) else ""
                position += 1
                if style != current:
                    painted += (RESET if current else "") + style
                    current = style
            painted += char
        out.append(painted + (RESET if current else ""))
    return "\r\n".join(out)


class TerminalClient:
    """Speaks to a terminal. Structured views are for browsers and are ignored here."""

    forms = False
    remembers = False

    def __init__(self, writer: asyncio.StreamWriter) -> None:
        self.writer = writer
        self.asking = "name"
        """What the next line answers: name, password, new_password or nothing (playing)."""
        self.name = ""
        self.colour = True
        self._echoing = True

    def write(self, value: str) -> None:
        if self.writer.is_closing():
            return
        if self.writer.transport.get_write_buffer_size() > 1_000_000:
            log.warning("terminal too slow; disconnecting")
            self.writer.transport.abort()
            return
        self.writer.write(value.encode("utf-8", "replace"))

    def send(self, message: dict[str, Any]) -> None:
        match message["t"]:
            case "hello":
                game = message["game"]
                greeting = [game["title"], game["tagline"], game["welcome"]]
                self.write("\r\n" + "\r\n".join(filter(None, greeting)) + "\r\n\r\n")
                self.write("What is your name? ")
            case "joined":
                self.asking = ""
                self.echo(True)
                self._lines(message["lines"])
            case "lines":
                self._lines(message["lines"])
            case "password_needed":
                self.asking = "password"
                self.echo(False)
                self.write("Password: ")
            case "ask_password":
                self.asking = "new_password"
                self.echo(False)
                self.write("New password: ")
            case "token":
                self.echo(True)
            case "refused":
                self.asking = "name"
                self.echo(True)
                said = "\r\n".join(textwrap.wrap(message["message"], WIDTH))
                self.write(f"\r\n{said}\r\nWhat is your name? ")
            case "bye":
                self.write(f"\r\n{message['message']}\r\n")

    def _lines(self, lines: list[dict[str, Any]]) -> None:
        self.write("\r\n" + "\r\n".join(render(line, self.colour) for line in lines) + "\r\n> ")

    def echo(self, on: bool) -> None:
        """Have the terminal show what is typed, or not. It is told only when that changes."""
        if on == self._echoing:
            return
        self._echoing = on
        self.writer.write(bytes([IAC, WONT if on else WILL, ECHO]))

    def close(self) -> None:
        self.writer.close()


def strip_negotiation(data: bytes) -> bytes:
    """Remove telnet option bytes from a line."""
    out, index = bytearray(), 0
    while index < len(data):
        if data[index] != IAC:
            out.append(data[index])
            index += 1
        elif index + 1 < len(data) and data[index + 1] in (WILL, WONT, DO, DONT):
            index += 3
        elif index + 1 < len(data) and data[index + 1] == SB:
            end = data.find(bytes([IAC, SE]), index)
            index = len(data) if end < 0 else end + 2
        else:
            index += 2
    return bytes(out)


async def serve_terminal(
    host: Host, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    from engine.server.messages import Password, Start

    peer = writer.get_extra_info("peername")
    client = TerminalClient(writer)
    session = Session(host, client, str(peer[0]) if peer else "")
    session.greet()
    try:
        while not writer.is_closing():
            timeout = IDLE_LOGIN_SECONDS if session.player is None else None
            data = await asyncio.wait_for(reader.readuntil(b"\n"), timeout)
            words = clean(strip_negotiation(data).decode("utf-8", "replace")).strip()
            if client.asking == "name":
                client.name = words[:40]
                if words:
                    await session.handle(Start(t="start", name=client.name))
                else:
                    client.write("What is your name? ")
            elif client.asking == "password":
                client.write("\r\n")
                await session.handle(Start(t="start", name=client.name, password=words[:200]))
            elif client.asking == "new_password":
                client.asking = ""
                client.echo(True)
                await session.handle(Password(t="password", password=words[:200]))
            elif words or session.wizard:
                await session.receive_line(words)
            else:
                client.write("> ")
            await writer.drain()
    except TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError:
        pass
    finally:
        host.depart(session)
        writer.close()


async def start_terminal(host: Host, address: str, port: int) -> asyncio.Server:
    async def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if not host.has_room(str(peer[0]) if peer else ""):
            writer.close()
            return
        await serve_terminal(host, reader, writer)

    return await asyncio.start_server(accept, address, port, limit=MAX_BYTES)
