"""How a claim passes from one person to the next, and goes wrong on the way."""

from __future__ import annotations

from dataclasses import dataclass, replace

from engine.api import (
    Claim,
    Entity,
    Event,
    Line,
    Memory,
    Met,
    View,
    World,
    capital,
    npc_id,
    regard,
    speech,
)
from games.long_ebb import senses
from games.long_ebb.compact.clauses import measure
from games.long_ebb.deeds import DeedKind, tell
from games.long_ebb.rumor.beliefs import MIN_CONFIDENCE, believe, note, weight_of

TELL_PERCENT = {"gossip": 85, "discreet": 8}
BEND_PERCENT = {"embroiders": 45, "exact": 2}
DEFAULT_TELL, DEFAULT_BEND = 35, 14


@dataclass(frozen=True, slots=True, kw_only=True)
class Gossiped(Event):
    """One person passed a claim to another."""

    kind = "gossiped"
    listener: str
    said: str
    about: str


def _percent(world: World, npc: Entity, table: dict[str, int], default: int) -> int:
    person = world.person(npc)
    traits = person.traits if person else ()
    return next((table[t] for t in traits if t in table), default)


def retell(world: World, teller: Entity, listener: Entity, claim: Claim) -> Claim | None:
    """The claim as it arrives in the listener's ear, or None if it does not convince."""
    trust = 0.72 + regard(world, listener, teller) / 400
    confidence = min(95, int(claim.confidence * trust))
    if confidence < MIN_CONFIDENCE:
        return None
    heard = replace(claim, confidence=confidence, source=teller.id, hops=claim.hops + 1)
    if world.rng.randrange(100) < _percent(world, teller, BEND_PERCENT, DEFAULT_BEND):
        heard = _bend(world, teller, heard)
    return heard


def _bend(world: World, teller: Entity, claim: Claim) -> Claim:
    """One small untruth, of the kind people make without noticing."""
    kind = world.content.find(DeedKind, claim.act)
    disliked = _disliked(world, teller, claim) if kind and kind.weight < 0 else []
    choices = ["place"]
    if kind and kind.worse:
        choices += ["worse", "worse"]
    if disliked:
        choices.append("blame")
    match world.rng.choice(choices):
        case "worse" if kind and kind.worse:
            return replace(claim, act=kind.worse)
        case "blame":
            return replace(claim, subject=world.rng.choice(disliked))
        case _:
            return replace(claim, place="")


def _disliked(world: World, teller: Entity, claim: Claim) -> list[str]:
    """Whom else the teller would sooner it had been."""
    person = world.person(teller)
    bonds = person.bonds.items() if person else ()
    known = sorted(npc_id(ref) for ref, feeling in bonds if feeling < 0)
    return [id for id in known if world.get(id) and id != claim.subject]


def gossip(world: World, event: Met) -> None:
    """When two people meet, one may pass on the best thing the other hasn't heard."""
    teller, listener = world.get(event.actor), world.get(event.other)
    if teller is None or listener is None or hushed(world, event.place or ""):
        return
    if world.rng.randrange(100) >= _percent(world, teller, TELL_PERCENT, DEFAULT_TELL):
        return
    claim = _juiciest(world, teller, listener)
    heard = retell(world, teller, listener, claim) if claim else None
    if heard and believe(world, listener, heard):
        world.emit(
            Gossiped(
                actor=teller.id,
                listener=listener.id,
                place=event.place,
                said=tell(world, heard),
                about=heard.id,
            )
        )


def _juiciest(world: World, teller: Entity, listener: Entity) -> Claim | None:
    known = {claim.root for claim in listener.need(Memory).claims.values()}
    return max(
        (
            claim
            for claim in teller.need(Memory).claims.values()
            if claim.root not in known and claim.subject != listener.id
        ),
        key=lambda c: (abs(weight_of(world, c)) * c.confidence, c.tick, c.id),
        default=None,
    )


def hushed(world: World, place: str) -> bool:
    """Whether the compact forbids carrying tales here."""
    return measure(world, "hush") is not None and "market" in place


def overhear(world: World, event: Gossiped) -> None:
    """Players with a good ear, or in good standing, pick up what is said near them."""
    listener = world.get(event.listener)
    claim = listener.need(Memory).claims.get(event.about) if listener else None
    if claim is None or event.place is None:
        return
    for person in world.characters(event.place):
        if person.kind == "player" and catches(world, person, event):
            note(world, person, replace(claim, source=event.actor or ""))


def catches(world: World, player: Entity, event: Gossiped) -> bool:
    teller = world.get(event.actor)
    return senses.has(player, "ear") or (teller is not None and regard(world, teller, player) >= 25)


def narrate(event: Gossiped, view: View) -> Line | None:
    refs = {"teller": event.actor or "", "other": event.listener}
    if catches(view.world, view.viewer, event):
        spans = view.phrase("{teller murmur} to {other}: ", **refs)
        said = capital(event.said)
        return Line(event.kind, [*spans, speech(f"“{said}, they say.”")], "quiet")
    return Line(
        event.kind,
        view.phrase("{teller} and {other} talk with their heads together.", **refs),
        "quiet",
    )
