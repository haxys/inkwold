"""One event, many onlookers: each reads their own line, and equal lines are made once."""

from __future__ import annotations

from collections import Counter

from engine.play.view import View
from engine.text import Line, text
from engine.world.events import Event, Moved, Said
from tests.support import bench_world


class Told(Event):
    kind = "test_told"


def test_onlookers_share_a_line_and_the_actor_gets_their_own() -> None:
    world, people = bench_world("Ada", "Bo", "Cy", "Dee")
    made: Counter[str] = Counter()
    inner = world.game.narrators[Said]

    def counting(event: Event, view: View) -> Line | None:
        made["said"] += 1
        return inner(event, view)

    world.game.narrators[Said] = counting
    try:
        ada = people[0]
        world.outbox.clear()
        world.emit(Said(actor=ada.id, place=ada.place, words="hello"))
        read = {d.to: d.line.plain for d in world.outbox}
    finally:
        world.game.narrators[Said] = inner
    assert read[ada.id].startswith("You say")
    assert {read[p.id] for p in people[1:]} == {"Ada says, “hello”"}
    assert made["said"] == 2


def test_the_one_who_moves_and_those_who_watch_read_different_lines() -> None:
    world, people = bench_world("Ada", "Bo", "Cy")
    ada, bo, cy = people
    world.outbox.clear()
    world.emit(Moved(actor=ada.id, place=ada.place, origin="", way="north"))
    lines = {d.to: d.line for d in world.outbox}
    assert lines[bo.id] is lines[cy.id]
    assert ada.id not in lines or lines[ada.id] is not lines[bo.id]


def test_a_narrator_that_looks_at_the_viewer_is_asked_for_each() -> None:
    world, people = bench_world("Ada", "Bo", "Cy")

    def personal(event: Event, view: View) -> Line:
        return Line("test_told", [text(world.name(view.viewer))])

    world.game.narrators[Told] = personal
    world.game.events[Told.kind] = Told
    try:
        world.outbox.clear()
        world.emit(Told(place=people[0].place))
        assert [d.line.plain for d in world.outbox] == ["Ada", "Bo", "Cy"]
    finally:
        del world.game.narrators[Told], world.game.events[Told.kind]
