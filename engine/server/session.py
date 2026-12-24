"""One connection, from greeting to goodbye, whatever the transport.

Clients exchange small JSON-shaped messages. A session validates them, enforces limits,
runs session-level commands, and forwards everything else to the simulation.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel, ValidationError

from engine.content.problems import Problem
from engine.content.yaml import dump_yaml, parse_yaml
from engine.inputs import Input, Join, Say, Summon, Tick
from engine.play import projection
from engine.play.parsing.parser import MAX_INPUT, MAX_LINE
from engine.play.parsing.readings import Ready
from engine.server.accounts import Bucket, TurnedAway
from engine.server.messages import (
    MAX_BUILDER_MESSAGE,
    MAX_MESSAGE,
    MESSAGES,
    Complete,
    Hello,
    Password,
    Redraw,
    SaveForm,
    Start,
    Typed,
)
from engine.server.turns import SessionTurn
from engine.server.vitals import status
from engine.simulation import Simulation
from engine.store import Account
from engine.studio.author import Author, Rejected
from engine.text import Line, text
from engine.world.entity import Entity, only_looking
from engine.world.names import player_id
from engine.world.world import Delivery, World

if TYPE_CHECKING:
    from engine.server.host import Host


log = logging.getLogger("inkwold.session")

PULSE_VIEW_TICKS = 5


class Client(Protocol):
    """How a session reaches the person at the other end."""

    remembers: bool
    """Whether it can bring somebody back later without a password."""

    def send(self, message: dict[str, Any]) -> None: ...
    def close(self) -> None: ...


class Session:
    def __init__(self, host: Host, client: Client, address: str) -> None:
        self.host = host
        self.client = client
        self.address = address
        self.account: Account | None = None
        self.character = ""
        """The name of whoever they are playing."""
        self.player: str | None = None
        self.sandbox: Simulation | None = None
        self.wizard: Any = None
        self.watching = False
        self.leaving = False
        """Whether they have been told that they can't come back, and may go."""
        self._typing = Bucket(rate=6, burst=25)
        self._asking = Bucket(rate=15, burst=40)
        self._sent: dict[str, str] = {}
        host.lobby.add(self)

    # --- Convenience --------------------------------------------------------------------------

    @property
    def world(self) -> World:
        return (self.sandbox or self.host.simulation).world

    @property
    def entity(self) -> Entity:
        if self.player is None:
            raise TurnedAway("Say who you are first.")
        return self.world.entities[self.player]

    @property
    def author(self) -> Author:
        account = self.account
        return Author(account.display, tuple(account.grants)) if account else Author("", ())

    @property
    def stranded(self) -> bool:
        """Whether leaving now would lose their characters, with nothing to come back with."""
        return bool(self.account and not self.account.password and not self.client.remembers)

    @property
    def names(self) -> list[str]:
        """Everyone they may play."""
        return self.host.store.characters(self.account) if self.account else []

    @property
    def account_name(self) -> str:
        return self.account.name if self.account else ""

    def submit(self, item: Input) -> None:
        """Change the world this person is in, which may be a private one."""
        if self.sandbox:
            self.hear(self.sandbox.apply(item))
        else:
            self.host.submit(item)

    def close(self, words: str) -> None:
        """End the connection, saying why."""
        self.client.send({"t": "bye", "message": words})
        self.client.close()

    def dismiss(self, words: str) -> None:
        """Send someone away for good, so that their character leaves at once."""
        self.close(words)
        self.host.depart(self, at_once=True)

    def show(self, line: Line) -> None:
        if self.player:
            if self.sandbox:
                self.hear([Delivery(self.player, line)])
            else:
                self.host.show(self.player, line)

    def warn_of(self, problems: Iterable[Problem]) -> None:
        """Tell a builder what is wrong with the files of the areas they may build in."""
        for problem in problems:
            if problem.path and self.author.may_edit(problem.path.parent.name):
                where = f"{problem.path.parent.name}/{problem.path.name}, line {problem.line}"
                said = f"In {where}: {problem.message}"
                self.show(Line("told", [text(said)], "warning"))

    def greet(self) -> None:
        game = self.host.game
        self.client.send(
            {
                "t": "hello",
                "game": {
                    "name": game.name,
                    "title": game.title,
                    "tagline": game.settings.tagline,
                    "welcome": game.settings.welcome,
                    "theme": game.settings.theme,
                    "shortcuts": [{"label": n, "cmd": c} for n, c in game.shortcuts],
                },
            }
        )

    # --- Receiving ----------------------------------------------------------------------------

    async def receive(self, payload: str) -> None:
        """Handle one raw message. Nothing a client sends can raise out of here."""
        builder = self.account is not None and bool(self.account.grants)
        if len(payload) > (MAX_BUILDER_MESSAGE if builder else MAX_MESSAGE):
            self.refuse("That's too long to send at once.")
            return
        try:
            message = MESSAGES.validate_json(payload)
        except ValidationError:
            self.host.metrics.count("bad_messages")
            self.refuse("That message didn't make sense.")
            return
        await self.handle(message)

    async def handle(self, message: BaseModel) -> None:
        started = time.perf_counter()
        try:
            match message:
                case Hello():
                    self._hello(message)
                case Start():
                    await self._start(message)
                case Typed():
                    self._typed(message.text)
                case Redraw():
                    self._redraw(message.text)
                case Complete():
                    self._complete(message.text)
                case Password():
                    await self._password(message.password)
                case SaveForm():
                    self._save_form(message)
        except (TurnedAway, Rejected) as refusal:
            self.refuse(str(refusal))
        except Exception:
            log.exception("message failed", extra={"player": self.player})
            self.refuse("Something went wrong with that. It has been noted.")
        self.host.metrics.time("response", time.perf_counter() - started)

    async def receive_line(self, words: str) -> None:
        """Handle a line from a transport that has no message format of its own."""
        await self.handle(Typed(t="line", text=words[: MAX_LINE + 1]))

    def refuse(self, words: str) -> None:
        if self.player:
            self.show(Line("refused", [text(words)], "warning"))
        else:
            self.client.send({"t": "refused", "message": words})

    # --- Arriving -----------------------------------------------------------------------------

    def _hello(self, message: Hello) -> None:
        if self.player:
            return
        if message.token:
            self._try_door()
            try:
                account = self.host.accounts.resume(message.token)
            except TurnedAway as refusal:
                self.client.send({"t": "expired", "message": str(refusal)})
                return
            self._enter(account, self.host.store.characters(account)[0], None, message.seen)

    def _try_door(self) -> None:
        if not self.host.sign_in_limit.take(self.address):
            raise TurnedAway("Too many attempts. Wait a few seconds.")

    async def _start(self, message: Start) -> None:
        if self.player:
            return
        self._try_door()
        accounts = self.host.accounts
        if accounts.needs_password(message.name):
            if not message.password:
                self.client.send({"t": "password_needed", "name": message.name.strip()})
                return
            account = await accounts.sign_in(message.name, message.password)
        else:
            account = await accounts.create(message.name, message.password)
        said, names = message.name.strip().casefold(), self.host.store.characters(account)
        character = next(name for name in names if name.casefold() == said)
        self._enter(account, character, accounts.issue_token(account), 0)
        if self.stranded:
            words = f"Until you set one with “password”, you can't come back as {character}."
            self.show(Line("told", [text(words)], "notice"))

    def play_as(self, character: str) -> None:
        """Leave whoever they are playing where they are, and be someone else."""
        account = self.account
        if account is None:
            raise TurnedAway("Say who you are first.")
        self.sandbox = self.wizard = None
        self.host.depart(self, at_once=True)
        self.player = None
        self._sent.clear()
        known = player_id(character) in self.world.entities
        self._enter(account, character, None, 0)
        if known and self.player:  # Whoever is new is shown round as they arrive.
            self.submit(Say(player=self.player, text="look"))

    def _enter(self, account: Account, character: str, token: str | None, seen: int) -> None:
        self.account, self.character = account, character
        self.player = self.host.enter(self, account, character)
        self.host.scrollback.catch_up(self.player, seen)
        transcript = self.host.scrollback.of(self.player)
        missed = [line for line in transcript.lines if line["n"] > seen]
        reply: dict[str, Any] = {
            "t": "joined",
            "player": {"id": self.player, "name": character},
            "grants": account.grants,
            "guest": account.password is None,
            "lines": missed[-100:],
        }
        if token:
            reply["token"] = token
        self.client.send(reply)
        self.host.mark(self.player)

    async def _password(self, password: str) -> None:
        if self.account is None:
            raise TurnedAway("Say who you are first.")
        await self.host.accounts.set_password(self.account, password)
        token = self.host.accounts.issue_token(self.account)
        self.client.send({"t": "token", "token": token})
        self.show(
            Line("told", [text("Your password is set. Other devices are signed out.")], "notice")
        )

    # --- Playing ------------------------------------------------------------------------------

    def _typed(self, words: str) -> None:
        if self.player is None:
            raise TurnedAway("Say who you are first.")
        if not self._typing.take():
            self.host.metrics.count("throttled")
            self.show(Line("refused", [text("Slow down a little.")], "warning"))
            return
        words = "".join(c for c in words if c.isprintable()).strip()
        if self.wizard is not None:
            self.wizard.answer(words)
            return
        if not words:
            return
        limit = MAX_LINE if self.account and self.account.grants else MAX_INPUT
        if len(words) > limit:
            raise TurnedAway(
                f"That is longer than {limit} characters, so nothing was done with it."
            )
        with only_looking():
            reading = self.world.game.parser.read(self.world, self.entity, words)
        if isinstance(reading, Ready) and reading.command.layer == "session":
            reading.command.run(SessionTurn(self, reading.args, words))
        else:
            self.submit(Say(player=self.player, text=words))
        self.host.mark(self.player)

    def _redraw(self, words: str) -> None:
        """Show an open sheet as it is now, or say that there is no longer a sheet to show.

        Whatever the command said instead is left out, since the player didn't ask.
        """
        if self.player is None or self.wizard is not None or not self._asking.take():
            return
        item = Say(player=self.player, text=words)
        heard = self.sandbox.apply(item) if self.sandbox else self.host.apply(item)
        mine = [each.line for each in heard if each.to == self.player]
        if not any(line.data.get("sheet") == "open" for line in mine):
            heard = [each for each in heard if each.to != self.player]
            self.client.send({"t": "sheet_over"})
        if self.sandbox:
            self.hear(heard)
        else:
            self.host.deliver(heard)

    def _complete(self, words: str) -> None:
        if self.player is None or not self._asking.take():
            return
        options = self.world.game.parser.complete(self.world, self.entity, words)
        self.client.send({"t": "complete", "for": words, "options": options})

    def _save_form(self, message: SaveForm) -> None:
        studio, author, type, id = self.host.studio, self.author, message.type, message.id
        try:
            studio.allow(author, type, id)
            raw = message.raw if message.raw is not None else parse_yaml(message.yaml)
            draft = studio.submit(author, type, id, raw, message.base)
        except (Rejected, ValueError) as error:
            why = str(error) if isinstance(error, Rejected) else f"That isn't valid YAML: {error}"
            self.client.send({"t": "form_refused", "id": id, "message": why})
            return
        raw = draft.raw if draft else studio.raw(author, type, id)
        definition, problems = studio.definition(author, type, id)
        self.client.send(
            {
                "t": "form_saved",
                "type": type,
                "id": id,
                "raw": raw,
                "yaml": dump_yaml(raw),
                "problems": [{"where": p.where, "message": p.message} for p in problems],
                "ok": definition is not None and not problems,
                "changed": draft is not None,
            }
        )

    # --- Playtesting --------------------------------------------------------------------------

    def hear(self, deliveries: list[Delivery]) -> None:
        if self.player is None:
            return
        transcript = self.host.scrollback.of(self.player)
        lines = [transcript.add(d.line) for d in deliveries if d.to == self.player]
        if lines:
            self.client.send({"t": "lines", "lines": lines})

    def enter_sandbox(self, simulation: Simulation, room: str) -> None:
        if self.account is None or self.player is None:
            return
        simulation.apply(Join(name=self.character, grants=tuple(self.account.grants)))
        self.sandbox = simulation
        self._sent.clear()
        moved = simulation.apply(Summon(player=self.player, room=room))
        self.hear(moved or simulation.apply(Say(player=self.player, text="look")))

    def leave_sandbox(self) -> bool:
        if self.sandbox is None:
            return False
        self.sandbox = None
        self._sent.clear()
        if self.player:
            self.submit(Say(player=self.player, text="look"))
        return True

    # --- Sending ------------------------------------------------------------------------------

    def pulse(self) -> None:
        """Called each tick: run a private world, and keep clocks and meters fresh."""
        if self.player is None:
            return
        if self.sandbox:
            self.hear(self.sandbox.apply(Tick()))
        self.host.meters.add(self.player, soon=True)
        phase = sum(self.player.encode()) % PULSE_VIEW_TICKS
        if self.sandbox or self.host.simulation.world.tick % PULSE_VIEW_TICKS == phase:
            self.host.mark(self.player, soon=False)
        if self.watching and self.author.may_edit("*"):
            self.client.send({"t": "admin", "data": status(self.host)})

    def send_view(self) -> None:
        """Send the parts of the view that differ from what this client last got."""
        if self.player is None or self.player not in self.world.entities:
            return
        self._send_parts(projection.view(self.world, self.entity))

    def send_meters(self) -> None:
        """Send the clock and the panels, every tick, so that they never go by fits and starts."""
        if self.player is not None and self.player in self.world.entities:
            self._send_parts(projection.meters(self.world, self.entity))

    def _send_parts(self, parts: dict[str, Any]) -> None:
        changed = {}
        for name, part in parts.items():
            encoded = json.dumps(part)
            if self._sent.get(name) != encoded:
                self._sent[name] = encoded
                changed[name] = part
        if changed:
            self.client.send({"t": "view", "parts": changed, "playtest": self.sandbox is not None})
