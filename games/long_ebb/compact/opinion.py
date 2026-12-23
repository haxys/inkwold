"""How people lean on a motion, and what they say when asked."""

from __future__ import annotations

from engine.api import Entity, Memory, World, npc_id, regard, score, speak
from games.long_ebb.compact.clauses import Clause, Compact, Proposal

WILL_SECOND = 20


def leaning(world: World, npc: Entity, motion: Proposal) -> int:
    """How strongly someone favours a motion. Below zero is against."""
    clause = world.content.find(Clause, motion.clause)
    if clause is None or world.person(npc) is None:
        return 0
    lean = _interest(world, npc, clause, motion.number) + _persuaded(npc, clause)
    if motion.repeal:
        lean = -lean
    proposer = world.get(motion.by)
    return lean + (regard(world, npc, proposer) // 4 if proposer else 0)


def _interest(world: World, npc: Entity, clause: Clause, number: int) -> int:
    """What a clause would do for someone, being who they are."""
    person = world.person(npc)
    traits = {*(person.traits if person else ()), *(["hungry"] if npc.vars.get("hungry") else [])}
    steps = number - clause.usual
    return (
        clause.voices.get(npc.proto or "", 0)
        + sum(weight for trait, weight in clause.interests.items() if trait in traits)
        + sum(steps * weight for trait, weight in clause.steeper.items() if trait in traits)
    )


def _persuaded(npc: Entity, clause: Clause) -> int:
    """What the things someone believes do to their view of a clause."""
    return sum(
        round(sway.weight * claim.confidence / 100)
        for claim in npc.need(Memory).claims.values()
        for sway in clause.sways
        if claim.act == sway.act and (sway.about is None or claim.subject == npc_id(sway.about))
    )


def citizens(world: World) -> list[Entity]:
    return [npc for npc in world.of_kind("npc") if (p := world.person(npc)) and "voice" in p.traits]


def answer(world: World, player: Entity, npc: Entity, topic: str) -> bool:
    """Say how they would vote on a clause, and roughly how strongly."""
    motion = _asked_about(world, player, topic)
    if motion is None:
        return False
    title = world.content.need(Clause, motion.clause).title
    speak(world, npc, player, f"‘{title}’? {_view(world, npc, motion)}")
    return True


def _asked_about(world: World, player: Entity, topic: str) -> Proposal | None:
    """The motion before the moot, or a clause as it might be put."""
    said = [w for w in topic.lower().split() if w not in {"the", "clause", "a"}]
    proposal = world.part(Compact).proposal
    if said and said[0] in {"vote", "motion", "proposal"} and proposal:
        return proposal
    found = [
        Proposal(ref, clause.usual, player.id, repeal=False, closes=0)
        for ref, clause in world.content.all(Clause).items()
        if score(said, [clause.title], False) >= 4 * len(said)
    ]
    return found[0] if len(found) == 1 else None


def _view(world: World, npc: Entity, motion: Proposal) -> str:
    person = world.person(npc)
    if person is None or "voice" not in person.traits:
        return "I've no hand to raise in the moot."
    lean = leaning(world, npc, motion)
    if lean >= WILL_SECOND:
        return "I'd second it myself."
    if lean > 0:
        return "I'd raise my hand for it. Just."
    if lean == 0:
        return "I could go either way."
    if lean > -WILL_SECOND:
        return "I don't care for it. I might be talked round."
    return "Over my dead body."
