"""How fast a world's clock runs beside its ticks, which each game chooses."""

from __future__ import annotations

import json

import pytest

from engine.api import Hour, lend, number
from engine.game import Game, Settings
from engine.inputs import TurnClock
from engine.simulation import Simulation
from engine.world.world import World
from tests.support import BENCH, Typist, bench, join


def paced(ticks_per_minute: int, seen: list[int] | None = None) -> Simulation:
    settings = Settings(start_room="yard.gate", ticks_per_minute=ticks_per_minute)
    game = Game("bench", "Bench", BENCH, settings)

    def strike(world: World, event: Hour) -> None:
        if seen is not None:
            seen.append(event.hour)

    game.on(Hour, strike)
    return Simulation(game, bench()[1], seed=1)


@pytest.fixture
def ada() -> Typist:
    return join(paced(4))


def test_a_minute_can_last_several_ticks(ada: Typist) -> None:
    world = ada.simulation.world
    assert world.clock == "07:00"
    ada.wait(3)
    assert world.clock == "07:00"
    ada.wait(1)
    assert world.clock == "07:01"
    assert world.ticks(10) == 40
    assert world.minutes_since(0) == 1


def test_each_hour_strikes_once() -> None:
    seen: list[int] = []
    join(paced(4, seen)).wait(4 * 60 * 3)
    assert seen == [8, 9, 10]


def test_what_is_lent_for_minutes_lasts_that_long_by_the_clock(ada: Typist) -> None:
    world = ada.simulation.world
    lend(world, ada.entity, "nerve", 5, minutes=2)
    ada.wait(7)
    assert number(world, ada.entity, "nerve") == 5
    ada.wait(1)
    assert number(world, ada.entity, "nerve") == 0


def test_the_clock_reads_the_same_after_a_game_changes_its_pace() -> None:
    fast = join(paced(1))
    fast.wait(130)
    fast.simulation.apply(TurnClock(minute_of_day=22 * 60))
    fast.wait(5)
    before = fast.simulation.world
    saved = json.loads(json.dumps(before.snapshot()))
    slow = Simulation.restore(paced(4).world.game, bench()[1], saved).world
    assert (slow.day, slow.clock) == (before.day, before.clock) == (1, "22:05")


def test_a_world_saved_before_the_clock_was_written_down_keeps_its_time() -> None:
    fast = join(paced(1))
    fast.wait(130)
    saved = json.loads(json.dumps(fast.simulation.world.snapshot()))
    del saved["minute"]
    saved["ahead"] = 15
    slow = Simulation.restore(paced(4).world.game, bench()[1], saved).world
    assert slow.clock == "09:25"
