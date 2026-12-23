"""What people believe, and what believing it does to them."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from pydantic import Field

from engine.api import (
    Claim,
    Component,
    Condition,
    Definition,
    Effect,
    Entity,
    Hour,
    Memory,
    NpcRef,
    RoomRef,
    RuleContext,
    World,
    begin_claim,
    npc_id,
    recall,
    room_id,
    shift_regard,
)
from games.long_ebb.deeds import DeedKind, DeedRef
from games.long_ebb.salt.moments import disproves

MIN_CONFIDENCE = 15

FADE_HOUR = 4
FADE_BY = 6


class Rumor(Definition):
    """Something an NPC already believes when the world begins."""

    holder: NpcRef
    """Who believes it to begin with."""
    act: DeedRef
    """What was done."""
    about: NpcRef = Field(description="Who is said to have done it.")
    what: str = Field(default="", description="An item id, or words.")
    room: RoomRef | None = None
    """Where it was done."""
    confidence: int = Field(default=70, ge=1, le=100)
    """How sure they are, out of 100."""


@dataclass(slots=True)
class Sown(Component):
    """Which authored rumors have been planted, so each is planted once."""

    rumors: list[str] = field(default_factory=list)


def weight_of(world: World, claim: Claim) -> int:
    kind = world.content.find(DeedKind, claim.act)
    return kind.weight if kind else 0


def _pull(world: World, claim: Claim) -> int:
    return round(weight_of(world, claim) * claim.confidence / 100)


def _about(world: World, npc: Entity, claim: Claim, change: int) -> None:
    """Have what someone thinks of a claim's subject follow what they believe of them."""
    subject = world.get(claim.subject)
    if subject and subject.id != npc.id:
        shift_regard(world, npc, subject, change)


def believe(world: World, npc: Entity, claim: Claim) -> bool:
    """Take a claim to heart if it is new or better founded. Returns whether it was.

    A claim that contradicts another only wins if it is the surer of the two.
    """
    rivals = [
        known
        for known in npc.need(Memory).claims.values()
        if known.root == claim.root
        or disproves(world, known, claim)
        or disproves(world, claim, known)
    ]
    if any(rival.confidence >= claim.confidence for rival in rivals):
        return False
    for rival in rivals:
        doubt(world, npc, rival)
    recall(world, npc, claim)
    _about(world, npc, claim, _pull(world, claim))
    return True


def doubt(world: World, npc: Entity, claim: Claim) -> None:
    """Stop believing a claim, and feel about its subject as if it had never been said."""
    npc.need(Memory).claims.pop(claim.id, None)
    _about(world, npc, claim, -_pull(world, claim))


def fade(world: World, event: Hour) -> None:
    """Once a day, hearsay grows less certain. What people saw, or were shown, does not.

    Those a rumor started with go on believing it, so it comes back until it is disproved.
    """
    if event.hour != FADE_HOUR:
        return
    for npc in world.of_kind("npc"):
        claims = npc.need(Memory).claims
        for claim in [claim for claim in claims.values() if claim.hops >= 2]:
            weaker = replace(claim, confidence=claim.confidence - FADE_BY)
            if weaker.confidence < MIN_CONFIDENCE:
                doubt(world, npc, claim)
                continue
            _about(world, npc, claim, _pull(world, weaker) - _pull(world, claim))
            claims[claim.id] = weaker


def note(world: World, player: Entity, claim: Claim) -> None:
    """Keep a claim in a player's own memory."""
    recall(world, player, replace(claim))


def sow(world: World) -> None:
    """Plant authored rumors that are new to this world."""
    sown = world.part(Sown).rumors
    for ref, rumor in world.content.all(Rumor).items():
        holder = world.npc(rumor.holder)
        if ref in sown or holder is None:
            continue
        sown.append(ref)
        place = room_id(rumor.room) if rumor.room else ""
        id = f"rumor/{ref}"
        believe(
            world,
            holder,
            Claim(
                id, rumor.act, npc_id(rumor.about), rumor.what, place, world.tick,
                rumor.confidence, hops=1, root=id,
            ),
        )  # fmt: skip


def _opposed(world: World, one: Claim, other: Claim) -> bool:
    """Whether one claim credits someone with what the other blames them for."""
    same = (one.subject, one.object) == (other.subject, other.object)
    return same and weight_of(world, one) * weight_of(world, other) < 0


class Believes(Condition):
    """An NPC believes someone did something. Leave out 'about' for the player."""

    act: DeedRef
    """What was done."""
    about: NpcRef | None = None
    """Who is said to have done it."""
    npc: NpcRef | None = Field(default=None, description="Leave out for this NPC.")

    def test(self, ctx: RuleContext) -> bool:
        who = ctx.world.npc(self.npc) if self.npc else ctx.this
        subject = npc_id(self.about) if self.about else (ctx.actor.id if ctx.actor else "")
        memory = who.get(Memory) if who else None
        return memory is not None and any(
            c.act == self.act and c.subject == subject for c in memory.claims.values()
        )


class Heard(Condition):
    """The player has been told that someone did something. Leave both out for anything."""

    act: DeedRef | None = None
    """What was done. Left out, anything will do."""
    about: NpcRef | None = None
    """Who is said to have done it. Left out, anyone."""

    def test(self, ctx: RuleContext) -> bool:
        memory = ctx.actor.get(Memory) if ctx.actor else None
        return memory is not None and any(
            c.source
            and (self.act is None or c.act == self.act)
            and (self.about is None or c.subject == npc_id(self.about))
            for c in memory.claims.values()
        )


class Convince(Effect):
    """An NPC, or everyone in this room, comes to believe something about someone."""

    act: DeedRef
    """What they are to believe was done."""
    about: NpcRef | None = Field(default=None, description="Leave out for the player.")
    npc: NpcRef | None = Field(default=None, description="Leave out for everyone here.")
    what: str = ""
    """What it was done to, if that matters."""

    def apply(self, ctx: RuleContext) -> None:
        world = ctx.world
        subject = npc_id(self.about) if self.about else (ctx.actor.id if ctx.actor else "")
        one = world.npc(self.npc) if self.npc else None
        crowd = [one] if one else world.characters(ctx.here.id) if ctx.here else []
        claim = begin_claim(world, self.act, subject, self.what, confidence=90, hops=1)
        for npc in crowd:
            if npc.kind != "npc":
                continue
            for known in list(npc.need(Memory).claims.values()):
                if _opposed(world, known, claim):
                    doubt(world, npc, known)
            believe(world, npc, replace(claim))
