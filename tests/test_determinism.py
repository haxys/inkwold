"""The same inputs from the same start always reach the same state."""

from __future__ import annotations

import json
from functools import lru_cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.game import Game, load_game
from engine.inputs import Input, Join, Leave, Say, Tick
from engine.play import projection
from engine.simulation import Simulation
from tests.support import bench, start

LINES = [
    "n", "s", "e", "w", "take all", "drop all", "take apple", "1", "2", "talk to wren", "look",
    "ring bell", "give apple to wren", "put pebble in crate", "travel to gate", "say hi",
]  # fmt: skip
GAME_LINES = {
    "long_ebb": [
        "down", "n", "s", "e", "w", "take all", "drop all", "give crate to oda", "1", "2", "look",
        "talk to oda", "ask oda about rumors", "buy bread", "recall", "recall 1", "work", "gather",
        "what now", "follow ada", "go back", "propose 1",
    ],
    "dead_air": [
        "in", "sign in", "n", "s", "e", "w", "take all", "1", "2", "air a record", "cue a record",
        "answer", "read bulletin", "talk", "board", "what now", "drop all",
    ],
    "cairnhold": [
        "take sword", "take shield", "take coat", "hold sword", "hold shield", "wear coat", "n",
        "e", "s", "w", "d", "u", "eat stew", "attack", "attack ada", "attack bo", "block", "dodge",
        "shove", "scorch", "stop", "inventory", "put away sword", "drop all", "talk to ide", "1",
        "work", "accept", "decline", "give up", "wares", "buy iron bar", "buy knife", "sell all",
        "leave knife for 9", "make knife", "gather", "sneak", "skills", "spells", "mend", "journal",
        "drink tonic", "unmake knife", "brew", "read notices",
    ],
}  # fmt: skip
PLAYERS = st.sampled_from(["player/ada", "player/bo"])


@lru_cache
def shipped(name: str) -> tuple[Game, ContentSet]:
    game = load_game(name)
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems
    return game, content


def sessions(lines: list[str]) -> st.SearchStrategy[list[Input]]:
    step: st.SearchStrategy[Input] = st.one_of(
        st.just(Tick()),
        st.sampled_from(["Ada", "Bo"]).map(lambda n: Join(name=n)),
        PLAYERS.map(lambda p: Leave(player=p)),
        st.builds(Say, player=PLAYERS, text=st.sampled_from(lines)),
    )
    return st.lists(step, max_size=60)


inputs = sessions(LINES)


@settings(max_examples=40, deadline=None)
@given(inputs, inputs)
def test_restoring_midway_changes_nothing(before: list[Input], after: list[Input]) -> None:
    straight = start(seed=7)
    for item in before:
        straight.apply(item)
    saved = json.loads(json.dumps(straight.world.snapshot()))
    resumed = Simulation.restore(*bench(), saved)
    assert resumed.world.digest() == straight.world.digest()
    for item in after:
        assert resumed.apply(item) == straight.apply(item)
    assert resumed.world.digest() == straight.world.digest()


@pytest.mark.parametrize("name", GAME_LINES)
@settings(max_examples=12, deadline=None)
@given(data=st.data())
def test_every_game_can_be_put_down_and_picked_up(name: str, data: st.DataObject) -> None:
    """The same promise with every system of a real game running, not only the engine's."""
    game, content = shipped(name)
    before, after = (data.draw(sessions(GAME_LINES[name])) for _ in range(2))
    straight = Simulation(game, content, seed=11)
    for item in [Join(name="Ada"), Join(name="Bo"), *before]:
        straight.apply(item)
        projection.view(straight.world, straight.world.entities["player/ada"])
    resumed = Simulation.restore(game, content, json.loads(json.dumps(straight.world.snapshot())))
    for item in after:
        assert resumed.apply(item) == straight.apply(item)
    assert resumed.world.digest() == straight.world.digest()


@settings(max_examples=40, deadline=None)
@given(inputs)
def test_every_entity_is_in_exactly_one_place(items: list[Input]) -> None:
    world = start(seed=3)
    for item in items:
        world.apply(item)
        entities = world.world.entities
        inside = [id for place in entities for id in (e.id for e in world.world.inside(place))]
        assert len(inside) == len(set(inside))
        placed = {e.id for e in entities.values() if e.place}
        assert set(inside) == placed


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=80))
def test_no_input_breaks_the_parser(text: str) -> None:
    world = start()
    world.apply(Join(name="Ada"))
    world.apply(Say(player="player/ada", text=text))
    world.world.game.parser.complete(world.world, world.world.entities["player/ada"], text)


@pytest.mark.parametrize("name", GAME_LINES)
def test_a_long_run_is_the_same_twice_and_after_a_restart(name: str) -> None:
    """Hundreds of minutes, so that wandering, trade, gossip and tides all have their turn."""
    game, content = shipped(name)

    def played(minutes: int) -> Simulation:
        simulation = Simulation(game, content, seed=5)
        simulation.apply(Join(name="Ada"))
        for line in GAME_LINES[name]:
            simulation.apply(Say(player="player/ada", text=line))
        for _ in range(minutes):
            simulation.apply(Tick())
        return simulation

    straight, again = played(700), played(400)
    resumed = Simulation.restore(game, content, json.loads(json.dumps(again.world.snapshot())))
    assert resumed.world.digest() == again.world.digest()
    for _ in range(300):
        resumed.apply(Tick())
    assert resumed.world.digest() == straight.world.digest()
