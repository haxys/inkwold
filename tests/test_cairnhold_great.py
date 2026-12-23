"""Creatures that take several people: being held, blows for everyone, and shoves for two."""

from __future__ import annotations

import pytest

from engine.api import begin_task, level, task_of
from engine.play.projection import meters
from engine.world.entity import Entity
from games.cairnhold.vitals.creatures import Blow, Foe
from games.cairnhold.vitals.fights import Fight, holder_of
from tests.band import band, fight_together
from tests.cairn import cairnhold, health, put
from tests.heroes import Hero
from tests.support import Typist


def beast(who: Typist, kind: str = "wood.sow") -> Entity:
    near = who.simulation.world.characters(who.entity.place or "")
    return next(e for e in near if e.proto == kind)


def aim(who: Typist, blow: str) -> Entity:
    """Have the sow start one of its blows at someone, about to land."""
    creature = beast(who)
    data = {"blow": f"wood.{blow}", "target": who.id}
    begin_task(who.simulation.world, creature, "blow", 6, data)
    return creature


@pytest.fixture
def pair() -> list[Hero]:
    """Two people who have started on the sow, with nothing yet on its way."""
    people = band(2, "seasoned", 1)
    for who in people:
        put(who, "wood.hollow")
        who.quick("attack")
    people[0].wait(4)
    return people


def test_a_great_creature_says_so_and_starts_nothing() -> None:
    (ada,) = band(1, "seasoned", 1)
    put(ada, "wood.hollow")
    assert "This would take two people" in ada.quick("look at sow")
    ada.wait(120)
    assert health(ada) == ada.now("health")
    assert not beast(ada).need(Fight).target


def test_whoever_is_held_can_do_nothing_until_a_friend_frees_them(pair: list[Hero]) -> None:
    ada, bram = pair
    world = ada.simulation.world
    aim(ada, "pin")
    ada.wait(6)
    assert holder_of(world, ada.entity)
    for refused in ("attack", "block", "dodge", "shove", "north"):
        assert "has hold of you" in ada.quick(refused)
    assert world.game.parser.pressing(world, ada.entity) == ["struggle"]
    assert "free Ada" in world.game.parser.pressing(world, bram.entity)
    assert "has hold of them" in bram.quick("look at ada")
    urgent = meters(world, bram.entity)["urgent"]
    assert "Free Ada" in [each["label"] for each in urgent]
    bram.quick("free ada")
    ada.wait(2)
    assert not holder_of(world, ada.entity)
    task = task_of(world, ada.entity)
    assert task
    assert task.name == "swing", "they go straight back to it"


def test_a_struggle_shortens_it(pair: list[Hero]) -> None:
    ada, _ = pair
    world = ada.simulation.world
    aim(ada, "pin")
    ada.wait(6)
    seconds = 0
    while holder_of(world, ada.entity):
        if not ada.busy("struggle"):
            ada.quick("struggle")
        ada.wait(1)
        seconds += 1
    assert 4 <= seconds <= 8
    assert "Nothing has hold of you" in ada.quick("struggle")
    assert "Nobody here is held" in ada.quick("free")


def test_being_held_hurts_whatever_someone_wears(pair: list[Hero]) -> None:
    ada, _ = pair
    aim(ada, "pin")
    ada.wait(6)
    before = ada.now("health")
    ada.wait(3)
    assert before - ada.now("health") >= 14


def test_what_holds_someone_lets_go_when_it_is_gone(pair: list[Hero]) -> None:
    ada, _ = pair
    world = ada.simulation.world
    creature = aim(ada, "pin")
    ada.wait(6)
    world.destroy(creature)
    assert not holder_of(world, ada.entity)
    ada.wait(1)
    ada.quick("north")
    assert ada.place == "wood.wallow"


def test_a_wide_blow_is_answered_by_each_of_them(pair: list[Hero]) -> None:
    ada, bram = pair
    world = ada.simulation.world
    aim(ada, "roll")
    before = [level(world, who.entity, "health") for who in pair]
    for who in pair:
        assert world.game.parser.pressing(world, who.entity) == ["block", "dodge", "shove"]
    bram.quick("dodge")
    ada.wait(6)
    assert level(world, ada.entity, "health") < before[0]
    assert level(world, bram.entity, "health") >= before[1]


def test_the_heaviest_blows_take_two_people_to_stop(pair: list[Hero]) -> None:
    ada, bram = pair
    world = ada.simulation.world
    creature = aim(ada, "stampede")
    ada.quick("shove")
    assert "One more of you would do it" in ada.wait(1)
    ada.quick("shove")
    assert "One more of you would do it" in ada.wait(1), "one person twice is still one"
    assert world.game.parser.pressing(world, bram.entity) == ["shove"]
    bram.quick("shove")
    bram.wait(1)
    task = task_of(world, creature)
    assert task is None or task.data["blow"] != "wood.stampede"


def test_every_great_creature_needs_each_kind_of_help() -> None:
    content = cairnhold()[1]
    great = [foe for foe in content.all(Foe).values() if foe.people > 1]
    assert sorted(foe.people for foe in great) == [2, 3, 3, 4]
    for foe in great:
        blows = [content.need(Blow, ref) for ref in foe.blows]
        assert any(blow.holds for blow in blows)
        assert any(blow.wide for blow in blows)
        assert any(blow.shoves > 1 for blow in blows)
        assert foe.wary is None, "nobody should walk into one by accident"


def test_a_party_that_helps_each_other_wins() -> None:
    won, _ = fight_together(band(2, "strong", 3), "wood.hollow")
    assert won
