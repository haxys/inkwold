"""The running service: one simulation, its journal, its clock, and everyone connected."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from engine.content.contentset import Change, ContentSet
from engine.content.definitions import Npc
from engine.content.problems import Problem
from engine.game import Game
from engine.inputs import Authorise, Forget, Input, Join, Leave, Publish, Tick
from engine.server.accounts import Accounts, Limiter, TurnedAway
from engine.server.library import Library
from engine.server.observe import Metrics, RecentProblems
from engine.server.redraw import RedrawQueue
from engine.server.transcripts import Scrollback
from engine.server.waking import wake
from engine.store import Account, Store
from engine.studio.studio import Published, Studio
from engine.text import Line
from engine.world.changes import Ledger
from engine.world.names import player_id
from engine.world.world import Delivery

if TYPE_CHECKING:
    from engine.replay import Recorder
    from engine.server.session import Session


log = logging.getLogger("inkwold.host")

CHECKPOINT_SECONDS = 30.0
FLUSH_SECONDS = 0.05
SCRIBE_SECONDS = 0.5
GRACE_SECONDS = 20.0
WATCH_SECONDS = 1.0
MAX_SANDBOXES = 8
MAX_LOBBY = 200
IDLE_LOGIN_SECONDS = 120.0


@dataclass(frozen=True, slots=True)
class HostOptions:
    data: Path
    seed: int = 1
    speed: float = 1.0
    """Multiplies the game's own pace. Used by tests."""
    watch: bool = True
    max_players: int = 500
    locked: str = ""
    """Why nobody may build here, if nobody may."""
    checkpoint_seconds: float = CHECKPOINT_SECONDS


class Host:
    def __init__(self, game: Game, options: HostOptions, recorder: Recorder | None = None) -> None:
        self.game = game
        self.options = options
        self.recorder = recorder
        self.metrics = Metrics()
        self.recent = RecentProblems()
        logging.getLogger().addHandler(self.recent)
        self.started = time.monotonic()
        self._ticked = self._saved = self.started
        self.closed = False
        self.failure = ""
        """Why the server could not start, for whoever started it."""
        self.store = Store(options.data / f"{game.name}.db")
        self.library = Library(game)
        self.simulation = wake(game, self.store, self.library, options.seed)
        self._ledger = Ledger()
        self.accounts = Accounts(self.store, self._characters, game.parser.vocabulary.names)
        first = {("room", game.settings.start_room): "New players start there."}
        self.studio = Studio(
            self.store, game.content_root, lambda: self.content, first, options.locked
        )
        self.sessions: dict[str, Session] = {}
        self.lobby: set[Session] = set()
        self.lobby_each = 20
        """How many connections from one address may wait at the door."""
        self.scrollback = Scrollback(self.store)
        self.sign_in_limit = Limiter(rate=0.5, burst=12)
        self.redraws = RedrawQueue(self._draw, partial(self.metrics.time, "views"))
        self.meters = RedrawQueue(self._move_meters, partial(self.metrics.time, "meters"))
        self._departures: dict[str, asyncio.TimerHandle] = {}
        self._flush_timer: asyncio.TimerHandle | None = None
        self._tasks: list[asyncio.Task[None]] = []
        if recorder:
            recorder.begin(self.simulation)

    def _characters(self) -> list[str]:
        return [npc.name for npc in self.content.all(Npc).values()]

    @property
    def content(self) -> ContentSet:
        return self.simulation.world.content

    @property
    def problems(self) -> list[Problem]:
        """What is wrong with the content files."""
        return self.library.problems

    # --- Starting and stopping ----------------------------------------------------------------

    async def start(self) -> None:
        self.checkpoint(content=True)
        work = [self._clock, self._saver, self._scribe]
        if self.options.watch:
            work.append(self._watcher)
        self._tasks = [asyncio.create_task(self._keep_going(job)) for job in work]

    async def _keep_going(self, job: Callable[[], Coroutine[Any, Any, None]]) -> None:
        """Start a background job again if it fails, so that time and saving never just stop."""
        while True:
            try:
                await job()
            except Exception:
                log.exception("background job failed", extra={"part": job.__name__.strip("_")})
            await asyncio.sleep(1.0)

    @property
    def healthy(self) -> bool:
        """Whether time is still passing and the world is still being saved."""
        now = time.monotonic()
        pace = self.game.settings.seconds_per_tick / self.options.speed
        return (
            now - self._ticked < 10 + 10 * pace
            and now - self._saved < 10 + 3 * self.options.checkpoint_seconds
        )

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        for session in [*self.sessions.values(), *self.lobby]:
            session.close("The world is going to sleep for a moment.")
        for player in self.simulation.world.players():
            self.submit(Leave(player=player.id))
        self.checkpoint()
        self.scrollback.save(self.sessions)
        self.closed = True
        for timer in [*self._departures.values(), self._flush_timer]:
            if timer:
                timer.cancel()
        self.redraws.close()
        self.meters.close()
        if self.recorder:
            self.recorder.end(self.simulation)
        self.store.close()
        logging.getLogger().removeHandler(self.recent)

    # --- The one way in -----------------------------------------------------------------------

    def submit(self, item: Input) -> None:
        """Journal an input, apply it, and pass on what players perceive."""
        self.deliver(self.apply(item))

    def apply(self, item: Input) -> list[Delivery]:
        """Journal an input and apply it. Whoever calls this passes on what players perceive."""
        self.store.log(item)
        if self.recorder:
            self.recorder.write(item)
        started = time.perf_counter()
        deliveries = self.simulation.apply(item)
        name = "tick" if isinstance(item, Tick) else "command"
        self.metrics.time(name, time.perf_counter() - started)
        self.metrics.count(f"input_{item.model_dump()['type']}")
        self._soon_flush()
        return deliveries

    def deliver(self, deliveries: Iterable[Delivery]) -> None:
        batches: dict[str, list[dict[str, Any]]] = {}
        for delivery in deliveries:
            batches.setdefault(delivery.to, []).append(
                self.scrollback.of(delivery.to).add(delivery.line)
            )
        for player, lines in batches.items():
            session = self.sessions.get(player)
            # Whoever is still coming in gets everything at once when they are.
            if session and session.player and session.sandbox is None:
                session.client.send({"t": "lines", "lines": lines})
            self.mark(player, soon=False)

    def show(self, player: str, line: Line) -> None:
        """Send a line that comes from the service and not from the world."""
        self.deliver([Delivery(player, line)])

    # --- Views --------------------------------------------------------------------------------

    def mark(self, player: str, soon: bool = True) -> None:
        """Note that what a player sees beside the transcript may have changed."""
        if player in self.sessions:
            self.redraws.add(player, soon)

    def _draw(self, player: str) -> None:
        session = self.sessions.get(player)
        if session:
            session.send_view()

    def _move_meters(self, player: str) -> None:
        session = self.sessions.get(player)
        if session:
            session.send_meters()

    def _soon_flush(self) -> None:
        if self._flush_timer is None:
            loop = asyncio.get_running_loop()
            self._flush_timer = loop.call_later(FLUSH_SECONDS, self._flush)

    def _flush(self) -> None:
        self._flush_timer = None
        self.store.flush()

    # --- People -------------------------------------------------------------------------------

    def enter(self, session: Session, account: Account, character: str) -> str:
        """Bring a character into the world, taking over any older connection to the account."""
        player = player_id(character)
        if player not in self.sessions and len(self.sessions) >= self.options.max_players:
            raise TurnedAway("The world is full just now. Try again in a few minutes.")
        elsewhere = "You connected from somewhere else."
        if old := self.sessions.pop(player, None):
            old.close(elsewhere)
        for other in [s for s in self.sessions.values() if s.account_name == account.name]:
            other.dismiss(elsewhere)
        timer = self._departures.pop(player, None)
        if timer:
            timer.cancel()
        self.lobby.discard(session)
        self.sessions[player] = session
        self.store.play(account, character, time.time())
        self.submit(Join(name=character, grants=tuple(account.grants)))
        self.metrics.gauge("players", len(self.sessions))
        log.info("joined", extra={"player": player})
        return player

    def has_room(self, address: str) -> bool:
        """Whether one more connection may wait at the door. No address may fill it alone."""
        waiting = sum(session.address == address for session in self.lobby)
        return len(self.lobby) < MAX_LOBBY and waiting < self.lobby_each

    def depart(self, session: Session, at_once: bool = False) -> None:
        """A connection ended. Wait a little before the character drifts off."""
        self.lobby.discard(session)
        player = session.player
        if player is None or self.sessions.get(player) is not session:
            return
        del self.sessions[player]
        self.metrics.gauge("players", len(self.sessions))
        if self.closed:
            return
        delay = 0.0 if at_once else GRACE_SECONDS
        loop = asyncio.get_running_loop()
        self._departures[player] = loop.call_later(delay, self._gone, player)

    def _gone(self, player: str) -> None:
        self._departures.pop(player, None)
        if player not in self.sessions:
            self.submit(Leave(player=player))

    def forget(self, character: str) -> None:
        """Delete a character that nobody is playing."""
        player = player_id(character)
        if player in self.sessions:
            raise TurnedAway(f"{character} is being played.")
        if timer := self._departures.pop(player, None):
            timer.cancel()
        self.submit(Forget(player=player))
        self.scrollback.forget(player)
        self.store.forget(character, player)
        log.info("character deleted", extra={"player": player})

    def set_grants(self, account: Account, grants: list[str]) -> None:
        account.grants = sorted(set(grants))
        self.store.save_account(account, time.time())
        session = self.session_of(account)
        if session and session.account:
            session.account.grants = list(account.grants)
        for player in self.players_of(account):
            self.submit(Authorise(player=player, grants=tuple(account.grants)))

    def players_of(self, account: Account) -> list[str]:
        """The ids of every character on an account."""
        return [player_id(name) for name in self.store.characters(account)]

    def session_of(self, account: Account) -> Session | None:
        """Where an account is connected, whichever of its characters is being played."""
        connected = (self.sessions.get(player) for player in self.players_of(account))
        return next((session for session in connected if session), None)

    # --- Content ------------------------------------------------------------------------------

    def released(self, published: Published) -> None:
        """Bring a builder's publication into the running world."""
        self._adopt(published.changes)
        self.reload()

    def _adopt(self, changes: Iterable[Change]) -> None:
        self.submit(Publish.of(changes))
        # The journal must not span a content change.
        self.checkpoint(content=True)
        for player in self.sessions:
            self.mark(player)

    def reload(self) -> int:
        """Pick up edits made on disk. Returns how many definitions changed."""
        content = self.library.reread(self.content)
        for session in self.sessions.values():
            session.warn_of(self.problems)
        changes = self.content.differences(content)
        if changes:
            self._adopt(changes)
            log.info("content reloaded", extra={"changes": len(changes)})
        # Same definitions, but with current file positions for later error messages.
        self.simulation.world.content = self.content.located(content)
        self.metrics.gauge("content_problems", len(self.problems))
        return len(changes)

    # --- Background work ----------------------------------------------------------------------

    async def _clock(self) -> None:
        interval = self.game.settings.seconds_per_tick / self.options.speed
        due = time.monotonic() + interval
        while True:
            await asyncio.sleep(max(0.0, due - time.monotonic()))
            late = time.monotonic() - due
            self.metrics.time("tick_lateness", max(0.0, late))
            due += interval
            if late > interval * 5:
                self.metrics.count("ticks_skipped", int(late / interval))
                due = time.monotonic() + interval
            self.submit(Tick())
            self._ticked = time.monotonic()
            for session in list(self.sessions.values()):
                session.pulse()

    async def _saver(self) -> None:
        while True:
            await asyncio.sleep(self.options.checkpoint_seconds)
            self.checkpoint()

    def checkpoint(self, content: bool = False) -> None:
        """Save the world. ``content`` saves the definitions it runs on as well."""
        started = time.perf_counter()
        world = self.simulation.world
        entries = world.content.entries.values()
        definitions = [(e.type, e.id, e.raw) for e in entries] if content else None
        changes = self._ledger.compare(world.entities, self.game.components)
        self.store.checkpoint(world.header(), changes, definitions)
        self._ledger.saved(changes)
        self._saved = time.monotonic()
        self.metrics.time("checkpoint", time.perf_counter() - started)
        self.metrics.gauge("entities", len(world.entities))
        self.metrics.gauge("checkpoint_changed", len(changes.bodies))

    async def _scribe(self) -> None:
        """Save scrollback a few people at a time, so that nobody waits while it is written."""
        while True:
            await asyncio.sleep(SCRIBE_SECONDS)
            share = SCRIBE_SECONDS / self.options.checkpoint_seconds
            self.scrollback.save(self.sessions, share)

    async def _watcher(self) -> None:
        while True:
            await asyncio.sleep(WATCH_SECONDS)
            if await asyncio.to_thread(self.library.changed):
                await asyncio.sleep(0.15)  # let an editor finish writing
                try:
                    self.reload()
                except Exception:
                    log.exception("content reload failed; still running on the last good content")
