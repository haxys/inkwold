"""The scenes that can be made out in a room's salt, authored or live."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from engine.api import (
    Claim,
    Conditions,
    Definition,
    Effect,
    Entity,
    NpcRef,
    Ref,
    RoomRef,
    RuleContext,
    World,
    capital,
    npc_id,
    passes,
)
from games.long_ebb import senses
from games.long_ebb.deeds import tell
from games.long_ebb.salt.traces import Salt, Trace, salted

FRESH_MINUTES = 6 * 60
OLD_MINUTES = 5 * 1440

SCENE_GAP = 4
LISTED = 12
"""How many moments from after the players came are listed."""
TITLE = 60
"""The most letters in a moment's title."""


class Echo(Definition):
    """A moment from before the players came, still held in a room's salt."""

    room: RoomRef
    """The place that remembers it."""
    title: str = Field(description="What the moment is called in the list.")
    when: str = Field(description="How long ago, in words: 'forty years ago'.")
    scene: tuple[str, ...] = Field(description="What is seen and heard, one line each.")
    needs: Conditions = Field(default=(), description="Who can make it out.")
    act: str = Field(default="", description="The deed it proves, if any.")
    who: NpcRef | None = Field(default=None, description="Who did it.")
    what: str = Field(default="", description="An item id or words for what it was done to.")
    refutes: tuple[Annotated[str, Ref("rumor")], ...] = Field(
        default=(), description="Rumors that nobody who has seen this can go on believing."
    )


@dataclass(frozen=True, slots=True)
class Moment:
    """A watchable scene, authored or live."""

    key: str
    title: str
    when: str
    lines: tuple[str, ...]
    claim: Claim | None = None
    echo: str = ""


def moments(world: World, player: Entity, room: Entity) -> list[Moment]:
    """What this player can make out here: what was here before them, then the newest."""
    context = world.context(player, room)
    old = [
        Moment(ref, echo.title, echo.when, echo.scene, _proof(world, ref, echo), ref)
        for ref, echo in world.content.all(Echo).items()
        if echo.room == room.proto
        and passes(echo.needs, context)
        and not room.vars.get(f"scoured_{ref}")
    ]
    live = [_moment(world, scene) for scene in reversed(_scenes(world, player, room))]
    return [*old, *live[:LISTED]]


def _scenes(world: World, player: Entity, room: Entity) -> list[list[Trace]]:
    """The traces someone can still read, with what happened close together kept together."""
    limit = OLD_MINUTES if senses.has(player, "eye") else FRESH_MINUTES
    scenes: list[list[Trace]] = []
    for trace in room.need(Salt).traces if salted(world, room) else []:
        if world.minutes_since(trace.tick) > (OLD_MINUTES if trace.claim else limit):
            continue
        if scenes and trace.tick - scenes[-1][-1].tick <= SCENE_GAP and trace.claim is None:
            scenes[-1].append(trace)
        else:
            scenes.append([trace])
    return scenes


def _moment(world: World, scene: list[Trace]) -> Moment:
    claim = next((trace.claim for trace in scene if trace.claim), None)
    title = capital(tell(world, claim) if claim else scene[0].words).rstrip(".")
    if len(title) > TITLE:
        title = title[: TITLE - 3].rsplit(" ", 1)[0] + "…"
    began = scene[0].tick
    when = _ago(world.minutes_since(began))
    return Moment(f"t{began}", title, when, tuple(trace.words for trace in scene), claim)


def _proof(world: World, ref: str, echo: Echo) -> Claim | None:
    if not echo.act or not echo.who:
        return None
    id = f"echo/{ref}"
    return Claim(id, echo.act, f"npc/{echo.who}", echo.what, f"room/{echo.room}", 0, root=id)


def disproves(world: World, truth: Claim, claim: Claim) -> bool:
    """Whether a claim that came out of the salt shows another to be false."""
    echo = world.content.find(Echo, truth.root.removeprefix("echo/"))
    if echo is None or claim.root.removeprefix("rumor/") not in echo.refutes:
        return False
    return truth.act == echo.act and truth.subject == npc_id(echo.who or "")


def _ago(minutes: int) -> str:
    if minutes < 2:
        return "just now"
    if minutes < 90:
        return f"{minutes} minutes ago"
    if minutes < 2880:
        return f"{round(minutes / 60)} hours ago"
    return f"{round(minutes / 1440)} days ago"


class Scour(Effect):
    """Wash an authored moment out of a room's salt for good."""

    echo: str
    """The moment, by id."""

    def apply(self, ctx: RuleContext) -> None:
        echo = ctx.world.content.find(Echo, self.echo)
        room = ctx.world.room(echo.room) if echo else None
        if room:
            room.vars[f"scoured_{self.echo}"] = True
