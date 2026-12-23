"""How a motion is put, seconded and counted."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Announced, Entity, Event, Moved, Panel, Row, Trip, World, link, set_out, text
from games.long_ebb.compact.clauses import Clause, Compact, Proposal, adopt, strike_out
from games.long_ebb.compact.opinion import WILL_SECOND, citizens, leaning

SECONDING_MINUTES = 90
VOTING_MINUTES = 120

SUMMONED = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class Decided(Event):
    """The moot counted hands on a motion ``actor`` proposed."""

    kind = "decided"
    clause: str
    carried: bool


def moot_rooms(world: World) -> list[Entity]:
    return [
        room
        for room in world.of_kind("room")
        if (d := world.place(room)) and "moot" in d.tags
    ]  # fmt: skip


def cry(world: World, words: str) -> None:
    world.emit(Announced(words=words, tone="notice"))


def deliberate(world: World) -> None:
    """Find a seconder among those present, and count hands when time is up."""
    compact = world.part(Compact)
    motion = compact.proposal
    if motion is None:
        return
    clause = world.content.find(Clause, motion.clause)
    if clause is None:
        compact.proposal = None
    elif not motion.second:
        _seek_second(world, motion, clause)
    elif world.tick >= motion.closes:
        _count(world, motion, clause)


def _seek_second(world: World, motion: Proposal, clause: Clause) -> None:
    present = (npc for room in moot_rooms(world) for npc in world.characters(room.id))
    willing = (
        npc for npc in present if npc.kind == "npc" and leaning(world, npc, motion) >= WILL_SECOND
    )
    if seconder := next(willing, None):
        back(world, motion, seconder)
    elif world.tick < motion.closes:
        _summon(world, motion)
    else:
        world.part(Compact).proposal = None
        cry(world, f"Nobody seconded “{clause.title}”. It falls.")


def _summon(world: World, motion: Proposal) -> None:
    """Bring those who would most like to second a motion to the hall.

    Several set out, because the tide or a shut gate may hold one of them up.
    """
    halls = {room.id for room in moot_rooms(world)}
    keen = [npc for npc in citizens(world) if leaning(world, npc, motion) >= WILL_SECOND]
    keen.sort(key=lambda npc: (-leaning(world, npc, motion), npc.id))
    for npc in keen[:SUMMONED] if halls else []:
        if npc.need(Trip).goal not in halls:
            set_out(world, npc, min(halls), "answering the moot bell")


def heed(world: World, event: Moved) -> None:
    """Give someone who has just walked into the hall the chance to second a motion."""
    motion = world.part(Compact).proposal
    if motion and not motion.second and event.place in {r.id for r in moot_rooms(world)}:
        deliberate(world)


def back(world: World, motion: Proposal, who: Entity) -> None:
    motion.second = who.id
    motion.closes = world.tick + world.ticks(VOTING_MINUTES)
    motion.votes[motion.by] = True
    motion.votes[who.id] = True
    clause = world.content.need(Clause, motion.clause)
    cry(
        world,
        f"The moot bell rings. {world.name(who)} has seconded “{clause.title}”. "
        "Hands will be counted within two hours.",
    )


def _count(world: World, motion: Proposal, clause: Clause) -> None:
    ayes, noes = _hands(world, motion)
    carried = ayes > noes
    compact = world.part(Compact)
    compact.proposal = None
    verb = "Repeal of" if motion.repeal else "Motion on"
    outcome = "Carried." if carried else "Lost."
    result = f"{verb} “{clause.title}”: {ayes} for, {noes} against. {outcome}"
    compact.record = [*compact.record[-19:], f"Day {world.day}. {result}"]
    cry(world, f"The moot bell rings twice. {result}")
    if carried and motion.repeal:
        strike_out(world, motion.clause, motion.by)
    elif carried:
        adopt(world, motion.clause, motion.number, motion.by)
    world.emit(Decided(actor=motion.by, clause=motion.clause, carried=carried, to=()))


def _hands(world: World, motion: Proposal) -> tuple[int, int]:
    """How many are for a motion, and how many against. Those with no view stay out of it."""
    votes = dict(motion.votes)
    for npc in citizens(world):
        if lean := leaning(world, npc, motion):
            votes.setdefault(npc.id, lean > 0)
    ayes = sum(votes.values())
    return ayes, len(votes) - ayes


def _rows(world: World, player: Entity) -> list[Row]:
    motion = world.part(Compact).proposal
    if motion is None:
        return []
    clause = world.content.find(Clause, motion.clause)
    if clause is None:
        return []
    left = max(0, world.minutes_since(motion.closes) * -1)
    if not motion.second:
        return [Row("Motion", (text(f"{clause.title}. Needs a second."),))]
    spans = (
        text(f"{clause.title}. {left} minutes left. "),
        link("yes", "vote yes"),
        text(" or "),
        link("no", "vote no"),
    )
    return [Row("Motion", spans)]


PANEL = Panel("moot", "The moot", _rows, order=30)
