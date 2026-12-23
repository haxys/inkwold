"""Cairnhold's repeated work: always possible, never the same twice running, and worth doing."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import pairwise

import pytest

from engine.api import Errand, Errands, Item, Room
from engine.play.errands.work import Job
from engine.simulation import Simulation
from engine.world.names import npc_id
from games.cairnhold.gathering import Source
from games.cairnhold.making import Recipe
from games.cairnhold.purse import silver_of
from games.cairnhold.skills.definitions import Learned, Perk
from games.cairnhold.stories import PayForWork
from games.cairnhold.vitals.creatures import Foe
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.vitals.fights import Bested
from games.cairnhold.wrought import Made, refresh
from tests.cairn import cairnhold, put
from tests.walker import Walker, arrive

JOBS = 500


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(*cairnhold(), seed=1))


def _seasoned(p: Walker) -> None:
    """Someone who has been everywhere and can do anything, so that they are asked for it all."""
    content = p.simulation.world.content
    learned = p.entity.need(Learned)
    learned.perks = list(content.all(Perk))
    learned.skills = {perk.skill: 60 for perk in content.all(Perk).values()}
    learned.grown["health"] = 900
    p.entity.need(Bested).kinds = {foe.npc: 1 for foe in content.all(Foe).values()}
    for room in content.all(Room):
        put(p, room)


def _do(p: Walker, errand: Errand, job: Job) -> None:
    """Do what was asked, short of the walking and the fighting, which have tests of their own."""
    world, task = p.simulation.world, errand.tasks[job.task]
    if errand.goal == "felled":
        put(p, task.at or "")
        left = job.count
        for _ in range(400):
            here = [e for e in world.characters(p.entity.place or "") if e.proto == task.npc]
            for creature in here[:left]:
                hurt(world, creature, 9999, p.entity)
                left -= 1
            world.settle()
            if not left:
                return
            p.wait(1)
        pytest.fail(f"never enough {task.npc} in {task.at}")
    elif errand.goal == "bring":
        for _ in range(job.count):
            item = world.spawn(task.item or "", p.id)
            if task.fit:
                item.put(Made(grade=2, maker=p.name))
    elif errand.goal == "visit":
        put(p, task.room or "")


def test_five_hundred_jobs_can_all_be_done(ada: Walker) -> None:
    ada.wait(6)
    _seasoned(ada)
    world = ada.simulation.world
    errands = world.content.all(Errand)
    state = ada.entity.need(Errands)
    seen: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for n in range(JOBS):
        ref = sorted(errands)[n % len(errands)]
        errand = errands[ref]
        giver = world.entities[npc_id(errand.giver)]
        for thing in world.items(ada.id):
            world.destroy(thing)
        put(ada, (giver.place or "").removeprefix("room/"))
        ada.type(f"work with {world.name(giver)}")
        ada.type(f"accept {errand.name}")
        job = state.jobs[ref]
        seen[ref].append((job.task, job.count))
        before, done = silver_of(ada.entity), state.done.get(ref, 0)
        _do(ada, errand, job)
        teller = giver
        if errand.goal == "deliver":
            teller = world.entities[npc_id(errand.tasks[job.task].npc or "")]
        put(ada, (teller.place or "").removeprefix("room/"))
        ada.type(f"work with {world.name(teller)}")
        assert state.done.get(ref, 0) == done + 1, (ref, job)
        assert silver_of(ada.entity) > before, (ref, job)
    for ref, jobs in seen.items():
        assert all(a != b for a, b in pairwise(jobs)), ref
        assert len({task for task, _ in jobs}) >= 0.6 * len(errands[ref].tasks), ref
        assert Counter(jobs).most_common(1)[0][1] < len(jobs) / 3, ref


def test_there_are_five_kinds_and_more(ada: Walker) -> None:
    errands = ada.simulation.world.content.all(Errand)
    assert len(errands) >= 5
    assert {e.goal for e in errands.values()} == {"felled", "bring", "deliver", "visit"}


def test_what_is_asked_for_is_where_it_is_said_to_be(ada: Walker) -> None:
    """Nobody is sent to look for something in the wrong place, or to make what can't be made."""
    content = ada.simulation.world.content
    foes = {foe.npc: foe for foe in content.all(Foe).values()}
    recipes = {recipe.makes: recipe for recipe in content.all(Recipe).values()}
    grown = {(s.room, s.item) for s in content.all(Source).values()}
    for ref, errand in content.all(Errand).items():
        for index, task in enumerate(errand.tasks):
            spot = f"{ref} {index}"
            place = content.find(Room, task.at or task.room)
            assert place, spot
            living = {r.npc for r in place.residents}
            if errand.goal == "felled":
                assert task.npc in living, spot
            elif errand.goal == "bring" and task.fit:
                recipe = recipes[task.item or ""]
                needed = [w for w in task.when if getattr(w, "at_least", 0) or hasattr(w, "perk")]
                assert recipe.at <= 10 or needed, f"{spot}: only ask people who can make it"
            elif errand.goal == "bring":
                spoils = {s.item for npc in living & foes.keys() for s in foes[npc].spoils}
                assert (task.at, task.item) in grown or task.item in spoils, spot


def test_an_order_is_only_for_your_own_work(ada: Walker) -> None:
    world = ada.simulation.world
    ada.find("hold.bera")
    ada.type("work", "accept an order")
    job = ada.entity.need(Errands).jobs["hold.order"]
    task = world.content.need(Errand, "hold.order").tasks[job.task]
    for _ in range(job.count):
        world.spawn(task.item or "", ada.id)
    assert "Bring" in ada.type("work"), "bought ones don't count"
    for _ in range(job.count):
        world.spawn(task.item or "", ada.id).put(Made(grade=1, maker="Ada"))
    before = silver_of(ada.entity)
    ada.type("work")
    assert silver_of(ada.entity) > before


def test_an_order_takes_the_plainest_that_will_do_and_pays_more_for_better(ada: Walker) -> None:
    world = ada.simulation.world
    ada.find("hold.bera")
    orders = ada.entity.need(Errands).jobs

    def hand_in(*grades: int) -> int:
        orders["hold.order"] = Job(task=0, count=1)
        for grade in grades:
            item = world.spawn("craft.knife", ada.id)
            item.put(Made(grade=grade, maker="Ada"))
            refresh(world, item)
        before = silver_of(ada.entity)
        ada.type("work")
        return silver_of(ada.entity) - before

    assert hand_in(4, 1) == 22
    assert [i.need(Made).grade for i in world.items(ada.id) if i.proto == "craft.knife"] == [4]
    assert hand_in() > 30


def test_an_order_pays_better_than_the_shop(ada: Walker) -> None:
    """The smith's own price for something is about half of what it is worth."""
    content = ada.simulation.world.content
    for task in content.need(Errand, "hold.order").tasks:
        pays = sum(effect.silver for effect in task.each if isinstance(effect, PayForWork))
        assert pays > content.need(Item, task.item or "").worth, task.item


def test_everyone_who_helped_is_paid(ada: Walker) -> None:
    ben = arrive(ada.simulation, "Ben")
    world = ada.simulation.world
    ada.wait(6)
    for who in (ada, ben):
        who.entity.need(Errands).jobs["hold.cull"] = Job(task=0, count=1)
        put(who, "pass.thicket")
    wolf = next(e for e in world.of_kind("npc") if e.proto == "pass.wolf")
    hurt(world, wolf, 5, ben.entity)
    hurt(world, wolf, 999, ada.entity)
    world.settle()
    assert ben.entity.need(Errands).jobs["hold.cull"].done == 1
    assert ada.entity.need(Errands).jobs["hold.cull"].done == 1
