"""One fault in a game's rules costs that part and nothing else."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest

from engine.content.files import load
from engine.content.rules import Condition
from engine.game import Game
from engine.inputs import Input, Join, Leave, Publish, Say, Tick
from engine.play import projection
from engine.play.panels import Panel
from engine.play.parsing.commands import command
from engine.simulation import Simulation
from engine.world.components import Claim, Memory
from engine.world.entity import Component, only_looking
from engine.world.events import Arrived, Event
from tests.support import bench_game, join


def broken(*args: Any) -> None:
    raise KeyError("a bug in a game")


@dataclass
class Tally(Component):
    count: int = 0


def count(world: Any, *_: Any) -> None:
    world.part(Tally).count += 1


@command("wobble", help="Falls over.")
def wobble(turn: Any) -> None:
    broken()


def with_faults() -> Game:
    """A game with a fault in every kind of rule, each followed by one that works."""
    game = bench_game()
    game.add_component("tally", Tally)
    game.add_job("gone", count)
    for run in (broken, count):
        game.add_system(run.__name__, run)
        game.on(Arrived, run)
        game.on_content(run)
        game.add_job(run.__name__, run)
    game.add_command(wobble)
    return game


def begin(game: Game) -> Simulation:
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems
    return Simulation(game, content)


def tally(simulation: Simulation) -> int:
    return simulation.world.part(Tally).count


def test_time_goes_on_past_every_kind_of_fault(caplog: pytest.LogCaptureFixture) -> None:
    simulation = begin(with_faults())
    assert tally(simulation) == 1, "content was settled by the rule after the faulty one"
    ada = join(simulation)
    assert tally(simulation) == 2, "her arrival was noticed"
    for job in ("broken", "count", "gone"):
        simulation.world.schedule(1, job, {})
    del simulation.game.jobs["gone"]  # As when a later version of the game drops one.
    ada.wait(1)
    assert tally(simulation) == 4, "the job and the system after the faulty ones still ran"
    assert simulation.world.tick == 1
    assert "Something went wrong" in ada.type("wobble")
    assert "Gate" in ada.type("look")
    parts = [str(getattr(r, "part", "")) for r in caplog.records if r.levelname == "ERROR"]
    assert sum("broken" in part for part in parts) == 4
    assert sum("_dispatch" in part for part in parts) == 1


def test_a_fault_is_the_same_on_replay() -> None:
    typed: list[Input] = [Join(name="Ada"), Tick(), Say(player="player/ada", text="wobble"), Tick()]
    ends = set()
    for _ in range(2):
        simulation = begin(with_faults())
        for item in typed:
            simulation.apply(item)
        ends.add(simulation.world.digest())
    assert len(ends) == 1


def test_a_part_that_would_not_be_saved_is_refused_at_once() -> None:
    @dataclass
    class Forgotten(Component):
        pass

    world = begin(bench_game()).world
    with pytest.raises(TypeError, match="add_component"):
        world.state.need(Forgotten)


def test_looking_changes_nothing() -> None:
    """Screens are drawn whenever a client needs one, so no recording could account for it."""

    @dataclass
    class Glance(Component):
        times: int = 0

    def rows(world: Any, player: Any) -> list[Any]:
        player.need(Glance).times += 1
        return []

    game = bench_game()
    game.add_component("glance", Glance)
    game.add_panel(Panel("glances", "Glances", rows))
    simulation = begin(game)
    ada = join(simulation)
    moth = {"name": "grey moth", "description": "It is there, or not.", "visible": [{"chance": 50}]}
    gate = dict(simulation.world.content.entries[("room", "yard.gate")].raw)
    gate["stock"] = [{"item": "yard.moth"}]
    changes = (("item", "yard.moth", moth), ("room", "yard.gate", gate))
    simulation.apply(Publish(changes=changes))
    ada.wait(2)
    assert ("item", "yard.moth") in simulation.world.content.entries
    world = simulation.world
    before = json.dumps(world.snapshot())
    for _ in range(20):
        projection.view(world, ada.entity)
        world.game.parser.complete(world, ada.entity, "take gr")
    assert json.dumps(world.snapshot()) == before


def test_content_cannot_reach_the_clock() -> None:
    simulation = begin(bench_game())
    ada = join(simulation)
    now = simulation.world.clock
    simulation.world.state.vars["clock_ahead"] = "soon"
    assert simulation.world.clock == now
    assert "Gate" in ada.type("look")


def test_people_leave_a_room_that_is_deleted() -> None:
    simulation = begin(bench_game())
    ada = join(simulation)
    ada.type("n")
    room = ada.place
    assert room != "yard.gate"
    simulation.apply(Publish(changes=(("room", room, None),)))
    assert ada.place == "yard.gate"
    ada.hear(simulation.apply(Tick()))
    assert "Gate" in ada.type("look")


def test_a_faulty_panel_or_condition_costs_only_itself(caplog: pytest.LogCaptureFixture) -> None:
    game = bench_game()

    class Unsound(Condition):
        """Always fails."""

        def test(self, ctx: Any) -> bool:
            raise ValueError("a bug in a condition")

    game.add_condition("unsound", Unsound)
    game.add_panel(Panel("bad", "Bad", broken))  # type: ignore[arg-type]
    game.add_panel(Panel("good", "Good", lambda world, player: []))
    game.add_describer(broken)  # type: ignore[arg-type]
    game.add_almanac(broken)  # type: ignore[arg-type]
    simulation = begin(game)
    ada = join(simulation)
    gate = dict(simulation.world.content.entries[("room", "yard.gate")].raw)
    prose = [{"text": "Never seen.", "when": [{"unsound": {}}]}, {"text": "A gate, still."}]
    gate["description"] = prose
    simulation.apply(Publish(changes=(("room", "yard.gate", gate),)))
    shown = projection.view(simulation.world, ada.entity)
    assert "A gate, still." in json.dumps(shown["place"]["scene"])
    assert "Never seen" not in json.dumps(shown)
    assert [panel["id"] for panel in shown["panels"]] == ["good"]
    assert "A gate, still." in ada.type("look")
    assert "It is" in ada.type("time")
    said = " ".join(str(getattr(r, "part", "")) for r in caplog.records)
    assert "Unsound" in said
    assert "broken" in said


def test_a_job_must_be_known_and_its_data_plain() -> None:
    world = begin(with_faults()).world
    with pytest.raises(TypeError, match=r"count.*plain.*set"):
        world.schedule(5, "count", {"who": {1, 2}})
    with pytest.raises(ValueError, match=r"no job called 'cuont'; did you mean 'count'"):
        world.schedule(5, "cuont", {})
    given = {"who": ["ada"]}
    world.schedule(5, "count", given)
    given["who"].append("bea")
    assert world.header()["agenda"][-1][3] == {"who": ["ada"]}, "it keeps its own copy"


def test_state_that_cannot_be_saved_costs_only_itself(caplog: pytest.LogCaptureFixture) -> None:
    simulation = begin(with_faults())
    ada = join(simulation)
    ada.entity.vars["odd"] = {1, 2}  # type: ignore[assignment]
    ada.entity.vars["fine"] = 3
    saved = simulation.world.dump_entities()[ada.id]
    assert saved["vars"] == {"fine": 3}
    json.dumps(saved)
    assert "odd" in [getattr(r, "part", "") for r in caplog.records]


def test_an_event_nobody_registered_is_refused() -> None:
    @dataclass(frozen=True, slots=True, kw_only=True)
    class Stray(Event):
        kind = "stray"

    with pytest.raises(TypeError, match="add_event"):
        begin(bench_game()).world.emit(Stray())


def test_looping_over_the_world_while_changing_it() -> None:
    world = begin(bench_game()).world
    for item in world.of_kind("item"):
        world.spawn(item.proto or "", item.place or "")
        world.destroy(item)


def test_conditions_cannot_change_flags_while_a_screen_is_drawn() -> None:
    world = begin(bench_game()).world
    with only_looking(), pytest.raises(RuntimeError, match="looked at"):
        world.set_var(world.state, "count", 1)


@pytest.mark.parametrize("form", ["wave", "wave at {character}", "greet {character}"])
def test_a_form_does_not_repeat_its_own_verb(form: str) -> None:
    @command("wave", form, help="Wave.", verbs=["greet"])
    def wave(turn: Any) -> None: ...

    with pytest.raises(ValueError, match="leave out"):
        bench_game().add_command(wave)


def test_the_start_room_outlives_its_definition() -> None:
    simulation = begin(bench_game())
    ada, zed = join(simulation), join(simulation, "Zed")
    simulation.apply(Leave(player=zed.id))
    ada.type("take lamp")
    before = ada.entity
    held = [e.id for e in simulation.world.items(ada.id)]
    simulation.apply(Publish(changes=(("room", "yard.gate", None),)))
    assert simulation.world.entities[ada.id] is before
    assert zed.id in simulation.world.entities
    assert [e.id for e in simulation.world.items(ada.id)] == held
    assert "Gate" in ada.type("look")


def test_witnesses_remember_any_memorable_event() -> None:
    @dataclass(frozen=True, slots=True, kw_only=True)
    class Mended(Event):
        kind = "mended"
        memorable = True
        what: str = ""

    def as_told(world: Any, event: Event) -> Claim | None:
        return Claim("x", "fixed", event.actor or "", "roof", "", 0) if event.place else None

    for special in (False, True):
        game = bench_game()
        game.add_event(Mended)
        if special:
            game.add_witness(as_told)
        simulation = begin(game)
        ada = join(simulation)
        npc = next(iter(simulation.world.of_kind("npc")))
        simulation.world.emit(Mended(actor=ada.id, place=npc.place, what="roof"))
        simulation.world.settle()
        claims = npc.need(Memory).claims.values()
        assert [(c.act, c.subject) for c in claims] == [("fixed" if special else "mended", ada.id)]
