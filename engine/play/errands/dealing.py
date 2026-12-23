"""Hearing what somebody needs, and settling up with them."""

from __future__ import annotations

from engine.content.rules import run
from engine.play.errands.definition import BRING, DELIVER
from engine.play.errands.offers import given_by, mark, offered
from engine.play.errands.work import Errands, Job, Work, under_way
from engine.play.numbers import worth_of
from engine.play.routines import rouse
from engine.text import Line, Span, link, strong, text
from engine.world.entity import Entity
from engine.world.events import ErrandChanged, Said
from engine.world.world import World


def discuss(world: World, who: Entity, npc: Entity) -> bool:
    """Settle whatever someone has done for a person or else hear what they need. False if none."""
    if settle(world, who, npc):
        return True
    said = False
    for ref, errand in given_by(world, npc):
        state = who.need(Errands)
        if job := state.jobs.get(ref):
            Work(world, who, ref, errand, job).show()
        elif offer := offered(world, who, ref, errand):
            present(offer, npc)
        said = said or ref in state.jobs or ref in state.offers
    return said


def present(work: Work, npc: Entity) -> None:
    """Have someone ask for something, and say how to answer."""
    world, who, errand = work.world, work.who, work.errand
    rouse(world, who, npc)
    _speak(work, npc, errand.asks[work.job.words % len(errand.asks)])
    take = link("Take it on", f"accept {errand.name}")
    spans: list[Span] = [strong(errand.name), text(": "), take]
    if sum(task.most - task.fewest + 1 for task in errand.tasks) > 1:
        spans += [text(" or ask for "), link("something else", f"decline {errand.name}")]
    world.show(who, Line("offers", [*spans, text(".")], "quiet"))


def _speak(work: Work, npc: Entity, words: str) -> None:
    to, said = work.who.id, work.fill(words)
    work.world.emit(Said(actor=npc.id, to=(to,), place=npc.place, words=said, listener=to))


def report(work: Work, how: str) -> None:
    """Let it be known that some work has been taken on, done or given up."""
    who = work.who.id
    changed = ErrandChanged(actor=who, to=(who,), errand=work.ref, name=work.errand.name, how=how)
    work.world.emit(changed)


# --- Settling up ------------------------------------------------------------------------------


def settle(world: World, who: Entity, npc: Entity) -> bool:
    """Finish everything that someone can finish by telling this person."""
    settled = False
    for work in under_way(world, who):
        if npc.proto == work.errand.giver and work.ready:
            _finish(work, npc, work.suitable())
        elif awaits(work, npc) and (parcel := work.suitable()):
            _finish(work, npc, parcel)
        else:
            continue
        settled = True
    return settled


def awaits(work: Work, npc: Entity) -> bool:
    """Whether someone is who a delivery is for."""
    return work.errand.goal == DELIVER and work.task.npc == npc.proto


def _finish(work: Work, npc: Entity, brought: list[Entity]) -> None:
    """End a job. Of what they have that would do, the least valuable is taken."""
    world, who, ref, errand, job = work.world, work.who, work.ref, work.errand, work.job
    state = who.need(Errands)
    del state.jobs[ref]
    state.last[ref] = mark(job)
    state.rests[ref] = world.tick + (world.ticks(errand.rest) if errand.rest else 0)
    state.done[ref] = state.done.get(ref, 0) + 1
    _speak(work, npc, world.rng.choice(errand.thanks))
    report(work, "done")
    taken = sorted(brought, key=lambda i: (worth_of(world, i), i.id))[: job.count]
    alike: dict[tuple[str, int], list[Entity]] = {}
    for item in taken:
        alike.setdefault((world.name(item), worth_of(world, item)), []).append(item)
    groups = [(same[0], len(same)) for same in alike.values()] or [(npc, job.count)]
    for this, count in groups:
        for effect in work.task.each:
            effect.repeat(world.context(who, this), count)
    for item in taken:
        world.destroy(item)
    run(errand.do, world.context(who, npc))


def receive(world: World, giver: Entity, receiver: Entity, item: Entity) -> bool:
    """Giving someone what they asked for is the same as reporting to them with it."""
    for work in under_way(world, giver):
        brings = work.errand.goal == BRING and work.errand.giver == receiver.proto
        if (brings or awaits(work, receiver)) and item in work.suitable():
            if not settle(world, giver, receiver):
                words = f"You keep hold of it until you have enough. {work.standing}"
                world.tell(giver, words, "quiet")
            return True
    return False


def take_back(world: World, job: Job) -> None:
    """Take back what was to be delivered, wherever it has got to."""
    if parcel := world.get(job.parcel):
        world.destroy(parcel)
