"""How characters feel about each other, and what they remember."""

from __future__ import annotations

from engine.world.components import Bonds, Claim, Memory
from engine.world.entity import Entity
from engine.world.world import World


def regard(world: World, who: Entity, whom: Entity) -> int:
    """How ``who`` feels about ``whom``: lived experience on top of what was authored."""
    bonds = who.get(Bonds)
    if bonds and whom.id in bonds.regard:
        return bonds.regard[whom.id]
    person = world.person(who)
    return person.bonds.get(whom.proto or "", 0) if person else 0


def shift_regard(world: World, who: Entity, whom: Entity, by: int) -> int:
    """Make someone like someone else more or less. Returns the new regard."""
    value = max(-100, min(100, regard(world, who, whom) + by))
    who.need(Bonds).regard[whom.id] = value
    return value


def begin_claim(
    world: World,
    act: str,
    subject: str,
    what: str = "",
    place: str = "",
    *,
    confidence: int = 100,
    hops: int = 0,
) -> Claim:
    """A claim that nobody has made before. Pass it to ``recall`` for whoever believes it."""
    world.serial += 1
    id = f"claim/{world.serial}"
    return Claim(id, act, subject, what, place, world.tick, confidence, hops=hops, root=id)


def recall(world: World, owner: Entity, claim: Claim) -> None:
    """Remember a claim, forgetting the least certain, oldest one if memory is full."""
    memory = owner.need(Memory).claims
    memory.pop(claim.id, None)
    memory[claim.id] = claim
    if len(memory) > world.game.settings.memory_capacity:
        weakest = min(memory.values(), key=lambda c: (c.confidence, c.tick, c.id))
        del memory[weakest.id]
