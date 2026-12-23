"""What comes of people being together: meeting, and remembering what they see."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from engine.play.minds import begin_claim, recall
from engine.world.components import Claim
from engine.world.entity import Entity
from engine.world.events import Event, Given, Met
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


MEET_EVERY = 10


def meet(world: World) -> None:
    """Pair off NPCs who share a room, so that company has consequences."""
    rooms: dict[str, list[Entity]] = {}
    for npc in world.of_kind("npc"):
        if npc.place:
            rooms.setdefault(npc.place, []).append(npc)
    for place, company in rooms.items():
        if len(company) < 2:
            continue
        first = world.rng.randrange(len(company))
        second = (first + 1 + world.rng.randrange(len(company) - 1)) % len(company)
        world.emit(Met(actor=company[first].id, other=company[second].id, place=place))


def remember(world: World, event: Event) -> None:
    """NPCs who see something memorable keep a first-hand claim about it."""
    if not event.memorable or not event.place:
        return
    told = (witness(world, event) for witness in (*world.game.witnesses, _witness))
    claim = next((claim for claim in told if claim), None)
    if claim is None:
        return
    for npc in world.characters(event.place):
        if npc.kind == "npc" and npc.id != event.actor:
            recall(world, npc, replace(claim))


def _witness(world: World, event: Event) -> Claim | None:
    """Who did what, and to what, for games that have nothing more particular to say."""
    if not event.actor:
        return None
    act = "gave" if isinstance(event, Given) else event.kind
    named = (getattr(event, name, None) for name in ("item", "target", "what"))
    what = next((value for value in named if isinstance(value, str)), "")
    return begin_claim(world, act, event.actor, what, event.place or "")


def install(game: Game) -> None:
    game.add_system("company", meet, every=MEET_EVERY)
    game.on(Event, remember)
