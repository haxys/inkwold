"""The deterministic core: inputs in, lines out.

A :class:`Simulation` owns a world and applies a journal of inputs to it. It performs no
I/O and never asks what time it is, so replaying the same inputs from the same snapshot
always ends in the same state.
"""

from __future__ import annotations

from typing import Any

from engine.content.contentset import Change, ContentSet
from engine.game import Game
from engine.inputs import (
    Authorise,
    Broadcast,
    Forget,
    Input,
    Join,
    Leave,
    Publish,
    Say,
    Summon,
    Tick,
    TurnClock,
)
from engine.play.describing import show_room
from engine.play.finding import meet_eyes
from engine.play.movement import end_talk, relocate
from engine.play.obeying import obey
from engine.world.components import Authority, Explored, Presence, Trip
from engine.world.entity import changing
from engine.world.events import Announced, Arrived, Left
from engine.world.names import player_id, room_id
from engine.world.world import Delivery, World


class Simulation:
    """A world, and the one way to change it."""

    def __init__(
        self,
        game: Game,
        content: ContentSet,
        seed: int = 1,
        saved: dict[str, Any] | None = None,
    ) -> None:
        self.game = game
        self.world = World(game, content, seed, saved)
        self.world.settle()

    @classmethod
    def restore(cls, game: Game, content: ContentSet, snapshot: dict[str, Any]) -> Simulation:
        """Carry on from a snapshot."""
        return cls(game, content, saved=snapshot)

    def apply(self, item: Input) -> list[Delivery]:
        """Apply one input completely, and return what players perceive as a result.

        This never raises. A fault in a game's rules costs the part that failed and nothing
        else, and does so identically on replay, so a bad input cannot stop a restart.
        """
        with changing():
            if not self.world.attempt("input", self._dispatch, item) and isinstance(item, Say):
                self._apologise(item.player)
            self.world.settle()
        out, self.world.outbox = self.world.outbox, []
        return out

    def _dispatch(self, item: Input) -> None:
        match item:
            case Tick():
                self._tick()
            case Say():
                self._line(item)
            case Broadcast():
                self.world.emit(Announced(words=item.words, tone="notice"))
            case TurnClock():
                self.world.turn_clock(item.minute_of_day)
            case Join():
                self._join(item)
            case Leave():
                self._leave(item)
            case Forget():
                self._forget(item)
            case Publish():
                self._publish(item)
            case Authorise():
                self._authorise(item)
            case Summon():
                self._summon(item)
            case _:
                raise TypeError(f"unknown input {type(item).__name__}")

    def _tick(self) -> None:
        world = self.world
        world.tick += 1
        for job, data in world.due():
            run = self.game.jobs.get(job)
            if run is None:
                self.game.log.warning("scheduled job is no longer known", extra={"part": job})
            else:
                world.attempt("job", run, world, data)
        for _name, every, offset, system in self.game.systems:
            if world.tick % every == offset % every:
                world.attempt("system", system, world)

    def _join(self, item: Join) -> None:
        world = self.world
        player = world.get(player_id(item.name))
        new = player is None
        start = room_id(self.game.settings.start_room)
        if player is None:
            player = world.add_player(item.name, start)
        elif player.place not in world.entities:
            world.move(player, start)
        player.need(Authority).grants = list(item.grants)
        presence = player.need(Presence)
        if presence.online:
            return
        world.set_online(player, True)
        world.emit(Arrived(actor=player.id, place=player.place))
        player.need(Explored).rooms.setdefault(player.place or start, world.tick)
        if new:
            for welcome in self.game.newcomers:
                welcome(world, player)
            show_room(world, player)
        meet_eyes(world, player)

    def _leave(self, item: Leave) -> None:
        player = self.world.get(item.player)
        if player and player.need(Presence).online:
            self.world.set_online(player, False)
            self.world.emit(Left(actor=player.id, place=player.place))

    def _forget(self, item: Forget) -> None:
        world, player = self.world, self.world.get(item.player)
        if player is None or player.kind != "player":
            return
        self._leave(Leave(player=player.id))
        world.settle()
        # What was added last may stand on what was there before it, so it is undone first.
        for farewell in reversed(self.game.farewells):
            world.attempt("farewell", farewell, world, player)
        world.settle()
        world.forget(player)

    def _line(self, item: Say) -> None:
        player = self.world.get(item.player)
        if player and player.need(Presence).online:
            obey(self.world, player, item.text)

    def _apologise(self, player: str) -> None:
        entity = self.world.get(player)
        if entity:
            self.world.tell(entity, "Something went wrong with that. It has been noted.", "error")

    def _publish(self, item: Publish) -> None:
        start = ("room", self.game.settings.start_room, None)
        changes = [Change(*change) for change in item.changes if change != start]
        content, problems = self.world.content.patched(changes)
        for problem in problems:
            self.game.log.warning("content problem", extra={"problem": str(problem)})
        self.world.adopt(content)

    def _authorise(self, item: Authorise) -> None:
        player = self.world.get(item.player)
        if player is None:
            return
        authority = player.need(Authority)
        if item.grants is not None:
            authority.grants = list(item.grants)
        if item.mute_minutes is not None:
            until = self.world.tick + self.world.ticks(item.mute_minutes)
            authority.muted_until = until if item.mute_minutes else 0

    def _summon(self, item: Summon) -> None:
        player, room = self.world.get(item.player), self.world.room(item.room)
        if player and room:
            player.drop(Trip)
            end_talk(player)
            relocate(self.world, player, room)
