"""What a developer making another game relies on: honest slots, names and checks."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from engine.api import Game, Panel, Turn, command
from engine.content.files import load
from engine.server.host import Host, HostOptions
from engine.simulation import Simulation
from engine.store import Store
from engine.studio.author import Author, Rejected
from engine.studio.studio import Studio
from tests.support import BENCH, Typist, bench_game, join


def begin(game: Game) -> Typist:
    content, _ = load(game.roots, game.types, game.rules)
    return join(Simulation(game, content))


@command("polish", "{it:thing}", help="Polish something.")
def polish(turn: Turn) -> None:
    turn.tell(f"You polish {turn.world.label(turn.entity('it'))}.")


@command("pick", "{it:thing}", help="Pick a lock.")
def pick(turn: Turn) -> None:
    turn.tell("The lock turns.")


def test_a_command_for_things_refuses_scenery_politely() -> None:
    game = bench_game()
    game.add_command(polish)
    ada = begin(game)
    assert ada.type("polish bell") == "You can only look at the brass bell."


def test_the_name_of_a_command_beats_another_word_for_an_older_one() -> None:
    game = bench_game()
    game.add_command(pick)
    ada = begin(game)
    assert "The lock turns." in ada.type("take lamp", "pick lamp")


def faults(game: Game) -> str:
    content, _ = load(game.roots, game.types, game.rules)
    return "\n".join(map(str, game.faults(content)))


def settled(**changes: Any) -> Game:
    game = bench_game()
    game.settings = replace(game.settings, **changes)
    return game


def test_checks_catch_a_game_that_does_not_fit_its_content() -> None:
    assert "did you mean 'yard.gate'?" in faults(settled(start_room="yard.gaet"))
    assert "no panel called 'tied'" in faults(settled(theme={"level": "tied/Water"}))
    game = bench_game()
    game.add_panel(Panel("tide", "Tide", lambda world, player: []))
    game.settings = replace(game.settings, theme={"level": "tide/Water"})
    assert "panel" not in faults(game)
    game.add_mechanic("wading", "Water slows you down.")
    assert "'wading'" in faults(game)


def test_a_file_nothing_reads_is_reported(tmp_path: Path) -> None:
    shutil.copytree(BENCH, tmp_path / "content")
    (tmp_path / "content/yard/item.yaml").write_text("bell:\n  name: bell\n", "utf-8")
    game = bench_game(tmp_path / "content")
    _, problems = load(game.roots, game.types, game.rules)
    assert any("item.yaml" in str(p) and "did you mean 'items.yaml'?" in str(p) for p in problems)


def test_a_server_will_not_open_without_a_first_room(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="start_room"):
        Host(settled(start_room="yard.gaet"), HostOptions(tmp_path))


def test_the_first_room_cannot_be_deleted() -> None:
    game = bench_game()
    content, _ = load(game.roots, game.types, game.rules)
    first = ("room", game.settings.start_room)
    studio = Studio(Store(":memory:"), BENCH, lambda: content, {first: "New players start there."})
    with pytest.raises(Rejected, match="New players start there"):
        studio.delete(Author("Ada", ("builder:*",)), *first)
