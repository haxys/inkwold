"""Bouts between people: every swing is seen coming, and each has an answer."""

from __future__ import annotations

import pytest

from engine.api import shift, task_of
from engine.inputs import Say
from engine.simulation import Simulation
from games.cairnhold.vitals.fights import Fight
from tests.cairn import armed, cairnhold, health, put
from tests.walker import Walker, arrive


@pytest.fixture
def pair() -> tuple[Walker, Walker]:
    """Two people in the ring, dressed alike."""
    ada = arrive(Simulation(*cairnhold(), seed=1))
    bo = arrive(ada.simulation, "Bo")
    for who in (ada, bo):
        put(who, "hold.gatehouse")
        armed(who)
        put(who, "hold.ring")
    return ada, bo


def seen_by(bo: Walker, ada: Walker, command: str) -> str:
    """What one of them reads while the other types."""
    said = ada.simulation.apply(Say(player=ada.id, text=command))
    return "\n".join(each.line.plain for each in said if each.to == bo.id)


def test_a_swing_is_seen_before_it_lands(pair: tuple[Walker, Walker]) -> None:
    ada, bo = pair
    said, world = seen_by(bo, ada, "attack bo"), ada.simulation.world
    assert "Ada draws back for a quick cut. Block, dodge or shove?" in said
    assert health(bo) == 100
    assert world.game.parser.pressing(world, bo.entity) == ["block", "dodge", "shove"]
    bo.wait(6)
    assert health(bo) < 100


@pytest.mark.parametrize(
    ("move", "answer", "stopped"),
    [
        ("attack", "block", True),
        ("heavy", "block", False),
        ("feint", "block", True),
        ("attack", "shove", False),
        ("heavy", "shove", True),
        ("feint", "shove", False),
        ("attack", "dodge", True),
        ("heavy", "dodge", True),
        ("feint", "dodge", True),
    ],
)
def test_each_move_has_its_answers(
    pair: tuple[Walker, Walker], move: str, answer: str, stopped: bool
) -> None:
    ada, bo = pair
    ada.type(f"{move} bo")
    bo.wait(2)
    bo.type(answer)
    bo.wait(5)
    lost = 100 - health(bo)
    assert (lost < 4) is stopped, lost


def test_a_feint_looks_just_like_the_real_thing(pair: tuple[Walker, Walker]) -> None:
    ada, bo = pair
    real = seen_by(bo, ada, "heavy bo")
    ada.type("stop")
    assert "something heavy" in real
    assert seen_by(bo, ada, "feint bo") == real.splitlines()[-1]


def test_whoever_is_blocked_is_open_to_the_next_blow(pair: tuple[Walker, Walker]) -> None:
    ada, bo = pair
    bo.type("attack ada")
    ada.type("attack bo")
    bo.wait(2)
    bo.type("block")
    while bo.entity.need(Fight).guard:
        bo.wait(1)
    world = ada.simulation.world
    mine, theirs = task_of(world, bo.entity), task_of(world, ada.entity)
    assert mine
    assert theirs
    assert mine.ends <= ada.entity.need(Fight).open < theirs.ends


def test_more_time_is_given_to_both(pair: tuple[Walker, Walker]) -> None:
    ada, bo = pair
    bo.type("more time")
    for who, other in ((ada, "bo"), (bo, "ada")):
        who.type(f"attack {other}")
        task = task_of(ada.simulation.world, who.entity)
        assert task
        assert task.ends - ada.simulation.world.tick >= 9
        who.type("stop")


def test_a_spell_is_seen_coming_and_a_shove_stops_it(pair: tuple[Walker, Walker]) -> None:
    ada, bo = pair
    assert "Ada gathers scorch between" in seen_by(bo, ada, "scorch bo")
    bo.type("shove")
    bo.wait(8)
    assert health(bo) == 100


def test_heavy_and_feint_are_for_people(pair: tuple[Walker, Walker]) -> None:
    ada, _ = pair
    ada.wait(6)
    put(ada, "pass.thicket")
    for how in ("heavy", "feint"):
        assert "That is for people" in ada.type(how)
    put(ada, "hold.ring")
    shift(ada.simulation.world, ada.entity, "stamina", -95)
    assert "haven't the breath" in ada.type("heavy bo")


def test_reading_the_other_wins(pair: tuple[Walker, Walker]) -> None:
    """Someone who answers what they see beats someone just as strong who only swings."""
    ada, bo = pair
    world = ada.simulation.world
    ada.type("attack bo")
    bo.type("attack ada")
    for _ in range(200):
        task = task_of(world, ada.entity)
        if task and task.name == "swing" and task.ends - world.tick == 2:
            bo.type("block")
        ada.wait(1)
        if ada.place != "hold.ring" or bo.place != "hold.ring":
            break
    assert (ada.place, bo.place) == ("hold.yard", "hold.ring")
