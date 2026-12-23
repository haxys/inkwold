"""Showing people what really happened."""

from __future__ import annotations

from dataclasses import dataclass, replace

from engine.api import (
    Claim,
    Entity,
    Event,
    Memory,
    Turn,
    World,
    command,
    regard,
    shift_regard,
    speak,
)
from games.long_ebb.deeds import DeedKind
from games.long_ebb.rumor.beliefs import believe, doubt
from games.long_ebb.salt.moments import disproves
from games.long_ebb.salt.reading import Casting

ON_GOOD_TERMS = 12
"""What someone feels, at the least, for a person they find they have wronged."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Shown(Event):
    """A player held something out for an NPC to look at."""

    kind = "shown"
    item: str
    viewer: str

    def subjects(self) -> tuple[str, ...]:
        return (self.viewer, self.item)


@command(
    "show",
    "{glass:held} to {who:npc}",
    "{who:npc} {glass:held}",
    help="Show someone something you carry, such as a moment cast in glass.",
    group="Rumors",
    details="A cast settles what happened. Whoever sees it drops any different story about the "
    "same thing, and thinks less of whoever told it to them.",
)
def show(turn: Turn) -> None:
    world, player = turn.world, turn.player
    npc, glass = turn.entity("who"), turn.entity("glass")
    casting = glass.get(Casting)
    world.tell(player, f"You hold the {world.name(glass)} out for {world.name(npc)} to see.")
    world.emit(Shown(actor=player.id, item=glass.id, viewer=npc.id, place=turn.here.id))
    if casting and casting.claim:
        _set_straight(world, player, npc, casting.claim)


def _set_straight(world: World, player: Entity, npc: Entity, truth: Claim) -> None:
    """Replace whatever this NPC believed about an event with what really happened."""
    rivals = [c for c in npc.need(Memory).claims.values() if _same_affair(world, c, truth)]
    wrong = [c for c in rivals if (c.act, c.subject) != (truth.act, truth.subject)]
    for claim in rivals:
        doubt(world, npc, claim)
    believe(world, npc, replace(truth, confidence=100, source=player.id, hops=1))
    for claim in wrong:
        _blame_teller(world, player, npc, claim)
    if not wrong:
        speak(world, npc, player, "Well. There it is, plain as salt.")
        return
    shift_regard(world, npc, player, 6)
    cleared = world.get(wrong[0].subject)
    if cleared and cleared.id != npc.id:
        shift_regard(world, npc, cleared, max(0, ON_GOOD_TERMS - regard(world, npc, cleared)))
    name = world.name(wrong[0].subject)
    speak(world, npc, player, f"Then it wasn't as I was told. I've been unfair to {name}.")


def _blame_teller(world: World, player: Entity, npc: Entity, claim: Claim) -> None:
    """Think less of whoever passed on something false, and least of a player who did."""
    source = world.get(claim.source)
    if source and source is not player:
        shift_regard(world, npc, source, -8)
        if source.kind == "player":
            shift_regard(world, npc, source, -17)


def _same_affair(world: World, claim: Claim, truth: Claim) -> bool:
    """Whether two claims are versions of one event."""
    if claim.root == truth.root or disproves(world, truth, claim):
        return True
    kinds = {claim.act, _worse(world, claim.act)} & {truth.act, _worse(world, truth.act)}
    same_thing = bool(claim.object) and claim.object == truth.object
    return bool(kinds - {""}) and same_thing


def _worse(world: World, act: str) -> str:
    kind = world.content.find(DeedKind, act)
    return (kind.worse or "") if kind else ""
