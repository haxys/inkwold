"""Making up something for someone to do."""

from __future__ import annotations

from collections.abc import Iterator

from engine.content.contentset import ContentSet
from engine.content.rules import passes
from engine.play.errands.definition import Errand
from engine.play.errands.work import Errands, Job, Work
from engine.world.entity import Entity
from engine.world.world import World


def given_by(world: World, npc: Entity) -> list[tuple[str, Errand]]:
    """Every errand someone might have for people."""
    index: dict[str, list[str]] = world.content.cached("errands_by_giver", _by_giver)
    return [(ref, world.content.need(Errand, ref)) for ref in index.get(npc.proto or "", ())]


def _by_giver(content: ContentSet) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for ref, errand in content.all(Errand).items():
        found.setdefault(errand.giver, []).append(ref)
    return found


def offered(world: World, who: Entity, ref: str, errand: Errand) -> Work | None:
    """What someone would be asked to do, which stays the same until they answer."""
    state = who.need(Errands)
    if ref in state.jobs or not passes(errand.when, world.context(who)):
        return None
    if state.rests.get(ref, 0) > world.tick:
        return None
    job = state.offers.get(ref)
    if job and job.task < len(errand.tasks):
        return Work(world, who, ref, errand, job)
    return invent(world, who, ref, errand)


def invent(
    world: World, who: Entity, ref: str, errand: Errand, refused: Job | None = None
) -> Work | None:
    """Offer someone something new: not what they did last, nor what they just turned down."""
    stale = {who.need(Errands).last.get(ref, "")} | ({mark(refused)} if refused else set())
    every = dict(_possible(world, who, errand))
    fresh = {i: [n for n in counts if f"{i}:{n}" not in stale] for i, counts in every.items()}
    choices = {i: counts for i, counts in fresh.items() if counts} or every
    if not choices:
        return None
    task = world.rng.choice(sorted(choices))
    job = Job(task, world.rng.choice(choices[task]), world.rng.randrange(len(errand.asks)))
    who.need(Errands).offers[ref] = job
    return Work(world, who, ref, errand, job)


def _possible(world: World, who: Entity, errand: Errand) -> Iterator[tuple[int, list[int]]]:
    """Each task that suits someone, and how many might be asked for."""
    context = world.context(who)
    for index, task in enumerate(errand.tasks):
        if passes(task.when, context):
            yield index, list(range(task.fewest, task.most + 1))


def mark(job: Job) -> str:
    """What tells one piece of work from another made from the same errand."""
    return f"{job.task}:{job.count}"
