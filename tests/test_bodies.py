"""What characters can have beyond a name: numbers, clothes, work that takes time, and kin.

None of it knows a genre, so it is tested on a cold beach.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest

from engine.api import (
    Entity,
    Game,
    Gauge,
    Row,
    Section,
    Settings,
    Turn,
    Unique,
    World,
    begin_task,
    capacity_of,
    carried,
    choice_slot,
    command,
    interrupt,
    lend,
    lent_by,
    level,
    link,
    most,
    number,
    shift,
    show_sheet,
    task_of,
    worth_of,
)
from engine.content.contentset import Change, ContentSet
from engine.content.files import load
from engine.inputs import Leave, Publish
from engine.play.projection import view
from engine.simulation import Simulation
from tests.support import Typist, join

SHORE = Path(__file__).parent / "shore"


@command("dig", help="Dig for bait.")
def dig(turn: Turn) -> None:
    begin_task(turn.world, turn.player, "dig", 5, {"bait": 2}, "digging for bait")


def _dug(world: World, who: Entity, data: dict[str, Any]) -> None:
    world.tell(who, f"You turn up {data['bait']} worms.")


def _dropped(world: World, who: Entity, data: dict[str, Any]) -> None:
    world.tell(who, "You leave the hole half dug.")


@command("chart", help="Look at the tide chart.")
def chart(turn: Turn) -> None:
    rows = (Row("High", (link("dig"),), 0.5),)
    show_sheet(turn.world, turn.player, "Tides", [Section("Today", rows, "Two highs.")], "chart")


@command("hum", "{tune:tune}", help="Hum something.")
def hum(turn: Turn) -> None:
    turn.tell(f"You hum {turn.args['tune']}.")


def shore_game() -> Game:
    game = Game("shore", "Shore", SHORE, Settings(start_room="shore.hut"))
    game.add_gauge(Gauge("breath", "Breath", 20, recovers=2))
    game.allow_wearing(["body"], held=["left hand", "right hand"])
    game.add_task("dig", _dug, _dropped)
    game.add_command(dig)
    game.add_command(chart)
    tunes = {"reel": ("the long reel",), "jig": ("the long jig", "Sally")}
    game.add_slot(choice_slot("tune", "a tune", lambda reader: tunes, "Nobody knows “{}”."))
    game.add_command(hum)
    game.add_shortcut("Tides", "chart")
    return game


@lru_cache
def shore() -> tuple[Game, ContentSet]:
    game = shore_game()
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return game, content


@pytest.fixture
def ada() -> Typist:
    return join(Simulation(*shore()))


def restarted(ada: Typist) -> Typist:
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    return Typist(Simulation.restore(*shore(), saved), ada.name)


def gulls(ada: Typist) -> list[Entity]:
    return [e for e in ada.simulation.world.of_kind("npc") if e.proto == "shore.gull"]


# --- Gauges -----------------------------------------------------------------------------------


def test_a_gauge_starts_full_empties_and_comes_back(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    assert (level(world, who, "breath"), most(world, who, "breath")) == (20, 20)
    assert shift(world, who, "breath", -9) == 11
    ada.wait(2)
    assert level(world, who, "breath") == 15
    ada.wait(10)
    assert level(world, who, "breath") == 20


def test_a_gauge_stays_between_nothing_and_full(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    assert shift(world, who, "breath", -99) == 0
    assert shift(world, who, "breath", 99) == 20


def test_a_gauge_survives_a_restart(ada: Typist) -> None:
    shift(ada.simulation.world, ada.entity, "breath", -9)
    again = restarted(ada)
    assert level(again.simulation.world, again.entity, "breath") == 11


def test_a_gauge_nobody_added_is_an_error(ada: Typist) -> None:
    with pytest.raises(ValueError, match="no gauge called 'breadth'; did you mean 'breath'"):
        level(ada.simulation.world, ada.entity, "breadth")


# --- Numbers and what lends to them -------------------------------------------------------------


def test_what_is_worn_lends_to_a_number_only_while_it_is_worn(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    ada.type("take coat")
    assert number(world, who, "warmth") == 0
    assert "You put on the heavy coat." in ada.type("wear coat")
    assert number(world, who, "warmth", base=1) == 6
    assert "You take off the heavy coat." in ada.type("take off coat")
    assert number(world, who, "warmth") == 0


def test_loans_of_one_kind_do_not_add_up_and_run_out(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    lend(world, who, "warmth", 3, minutes=10, kind="stove")
    lend(world, who, "warmth", 5, minutes=4, kind="stove")
    lend(world, who, "warmth", 1, minutes=10, kind="soup")
    assert number(world, who, "warmth") == 6
    ada.wait(5)
    assert number(world, who, "warmth") == 4
    ada.wait(6)
    assert number(world, who, "warmth") == 0


def test_content_can_lend_and_ask_about_a_number(ada: Typist) -> None:
    ada.type("take coat", "wear coat")
    assert "hardly feel it" in ada.type("out")
    ada.type("take off coat")
    assert "hardly feel it" not in ada.type("look")
    ada.type("in", "warm hands", "take jumper", "wear jumper", "out")
    assert "hardly feel it" in ada.type("look")


def test_capacity_is_a_number_like_any_other(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    before = capacity_of(world, who)
    assert "The most you can carry is" in ada.type("take anchor")
    ada.type("take jumper", "wear jumper")
    assert capacity_of(world, who) == before + 3
    assert "You take the anchor" in ada.type("take anchor")
    assert "couldn't carry the rest" in ada.type("take off jumper")


# --- Wearing ----------------------------------------------------------------------------------


def test_putting_something_on_takes_off_what_was_there(ada: Typist) -> None:
    ada.type("take coat", "take jumper", "wear coat")
    assert "You take off the heavy coat." in ada.type("put on jumper")
    assert [e.proto for e in ada.simulation.world.worn(ada.entity).values()] == ["shore.jumper"]


def test_something_can_need_two_places(ada: Typist) -> None:
    ada.type("take oars", "take torch", "hold torch", "wield oars")
    world = ada.simulation.world
    assert {e.proto for e in world.worn(ada.entity).values()} == {"shore.oars"}
    assert set(world.worn(ada.entity)) == {"left hand", "right hand"}
    ada.type("hold torch")
    assert set(world.worn(ada.entity)) == {"right hand"}


def test_what_is_worn_has_to_come_off_before_it_goes(ada: Typist) -> None:
    ada.type("take coat", "wear coat")
    assert "Take it off first" in ada.type("drop coat")
    assert "Take it off first" in ada.type("give coat to ness")
    assert ada.type("take torch", "drop all") == "You take the torch.\nYou set the torch down."


def test_the_spare_goes_before_the_one_that_is_worn(ada: Typist) -> None:
    ada.type("take coat", "wear coat", "take coat")
    assert "You set the heavy coat down" in ada.type("drop coat")
    assert ada.simulation.world.worn(ada.entity)


def test_the_inventory_and_onlookers_say_what_is_worn(ada: Typist) -> None:
    ada.type("take coat", "take torch", "wear coat")
    listed = ada.type("inventory")
    assert "You are carrying a torch." in listed
    assert "You have on a heavy coat." in listed
    bo = join(ada.simulation, "Bo")
    assert "They have on a heavy coat." in bo.type("look at ada")


def test_what_is_in_the_hands_reads_that_way(ada: Typist) -> None:
    ada.type("take torch", "take coat", "wear coat")
    assert "You take the torch in hand." in ada.type("hold torch")
    assert "You have on a heavy coat. You are holding a torch." in ada.type("inventory")
    assert "Put it away first" in ada.type("drop torch")
    assert "You put the torch away." in ada.type("put away torch")


def test_some_things_cannot_be_worn(ada: Typist) -> None:
    ada.type("take jumper")
    assert "can't put on Ness" not in ada.type("wear ness")
    ada.type("drop jumper", "take torch", "drop torch")
    ada.simulation.world.spawn("shore.anchor", ada.id)
    assert "The anchor isn't something to put on." in ada.type("wear anchor")


def test_clothes_survive_a_restart(ada: Typist) -> None:
    ada.type("take coat", "wear coat")
    again = restarted(ada)
    assert number(again.simulation.world, again.entity, "warmth") == 5


def test_a_place_nobody_has_is_reported() -> None:
    _, content = shore()
    raw = {"name": "hat", "description": "Felt.", "wear": "head"}
    changed, _ = content.patched([Change("item", "shore.hat", raw)])
    assert any("nowhere called 'head'" in str(p) for p in changed.check_links())


def test_games_without_clothes_have_no_words_for_them() -> None:
    game = Game("plain", "Plain", SHORE, Settings(start_room="shore.hut"))
    assert "wear" not in game.vocabulary.commands
    assert "wearing" not in game.mechanics


# --- One of a kind ---------------------------------------------------------------------------


def test_one_item_can_be_better_than_others_of_its_kind(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    coat = world.spawn("shore.coat", ada.id)
    coat.name = "patched coat"
    coat.put(Unique({"warmth": 3}, "Someone has mended it well.", 12))
    ada.type("wear patched coat")
    assert number(world, who, "warmth") == 8
    assert lent_by(world, coat) == {"warmth": 8}
    assert worth_of(world, coat) == 12
    assert "mended it well" in ada.type("look at patched coat")
    again = restarted(ada)
    assert number(again.simulation.world, again.entity, "warmth") == 8


def test_the_plain_one_is_used_up_first(ada: Typist) -> None:
    world = ada.simulation.world
    coat = world.spawn("shore.coat", ada.id)
    coat.put(Unique({"warmth": 3}))
    plain = world.spawn("shore.coat", ada.id)
    assert carried(world, ada.entity, "shore.coat") == [plain, coat]


def test_several_of_a_kind_are_one_card(ada: Typist) -> None:
    world = ada.simulation.world
    first = world.spawn("shore.coat", ada.id)
    for _ in range(2):
        world.spawn("shore.coat", ada.id)
    mended = world.spawn("shore.coat", ada.id)
    mended.put(Unique({"warmth": 3}))
    cards = view(world, ada.entity)["inventory"]["items"]
    names = [c["name"] for c in cards if "coat" in c["name"]]
    assert len(names) == 2
    assert names[0].startswith("3 ")
    ada.type(f"wear #{first.id}")
    cards = view(world, ada.entity)["inventory"]["items"]
    assert len([c for c in cards if "coat" in c["name"]]) == 3


# --- Sheets and choices -----------------------------------------------------------------------


def test_a_sheet_is_lines_that_a_terminal_can_print(ada: Typist) -> None:
    assert ada.type("chart") == "Tides\nToday\nTwo highs.\nHigh: dig"
    assert [line.data["sheet"] for line in ada.lines[-4:]] == ["open", "section", "note", "row"]


def test_a_command_can_ask_for_one_of_a_list(ada: Typist) -> None:
    assert ada.type("hum sally") == "You hum jig."
    assert ada.type("hum the reel") == "You hum reel."
    assert "the long reel" in ada.type("hum long")
    assert ada.type("1") == "You hum reel."
    assert "Nobody knows “tango”" in ada.type("hum tango")


# --- Work that takes time ---------------------------------------------------------------------


def test_work_finishes_when_its_time_comes(ada: Typist) -> None:
    ada.type("dig")
    task = task_of(ada.simulation.world, ada.entity)
    assert task
    assert task.doing == "digging for bait"
    assert "worms" not in ada.wait(4)
    assert "You turn up 2 worms." in ada.wait(1)
    assert task_of(ada.simulation.world, ada.entity) is None


@pytest.mark.parametrize("way", ["stop", "out"])
def test_stopping_or_leaving_breaks_it_off(ada: Typist, way: str) -> None:
    ada.type("dig")
    assert "half dug" in ada.type(way)
    assert "worms" not in ada.wait(9)


def test_it_goes_on_across_a_restart_and_stops_when_they_leave(ada: Typist) -> None:
    ada.type("dig")
    again = restarted(ada)
    assert "worms" in again.wait(5)
    ada.simulation.apply(Leave(player=ada.id))
    assert task_of(ada.simulation.world, ada.entity) is None


def test_whoever_is_gone_finishes_nothing(ada: Typist) -> None:
    world = ada.simulation.world
    gull = world.spawn_npc("shore.gull", "room/shore.hut")
    done: list[str] = []

    def fly(world: World, who: Entity, data: dict[str, Any]) -> None:
        done.append(who.id)
        if world.get(gull.id):
            world.destroy(gull)

    world.game.tasks["fly"] = (fly, None)
    try:
        begin_task(world, ada.entity, "fly", 1)
        begin_task(world, gull, "fly", 1)
        ada.wait(3)
    finally:
        del world.game.tasks["fly"]
    assert done == [ada.id]


def test_only_work_that_is_going_on_can_be_broken_off(ada: Typist) -> None:
    assert not interrupt(ada.simulation.world, ada.entity)
    ada.type("dig")
    assert interrupt(ada.simulation.world, ada.entity)


# --- Many of a kind ---------------------------------------------------------------------------


def test_a_room_keeps_several_of_a_kind(ada: Typist) -> None:
    ada.wait(6)
    assert len({g.id for g in gulls(ada)}) == 2
    assert "watching your lunch" in ada.type("out")
    assert "wants something" in ada.type("look at gull 2")
    ada.wait(30)
    assert {g.place for g in gulls(ada)} == {"room/shore.sand"}, "they stay about"


def test_one_that_is_gone_is_replaced_in_its_own_time(ada: Typist) -> None:
    ada.wait(100)
    world = ada.simulation.world
    world.destroy(gulls(ada)[0])
    ada.wait(28)
    assert len(gulls(ada)) == 1
    ada.wait(12)
    assert len(gulls(ada)) == 2


def test_a_restart_or_an_edit_does_not_bring_one_back_early(ada: Typist) -> None:
    ada.wait(6)
    ada.simulation.world.destroy(gulls(ada)[0])
    ada.wait(6)
    again = restarted(ada)
    again.simulation.apply(Publish(changes=()))
    again.wait(6)
    assert len(gulls(again)) == 1


def test_one_can_be_brought_in_anywhere(ada: Typist) -> None:
    world = ada.simulation.world
    gull = world.spawn_npc("shore.gull", "room/shore.hut")
    assert "herring gull" in ada.type("look")
    ada.wait(20)
    assert gull.place == "room/shore.hut", "home is where it appeared"


def test_nobody_can_live_in_two_places() -> None:
    _, content = shore()
    raw = {"name": "Dune", "description": "Dry.", "residents": [{"npc": "shore.keeper"}]}
    changed, _ = content.patched([Change("room", "shore.dune", raw)])
    assert any("'many: true'" in str(p) for p in changed.check_links())


def test_a_gauge_can_depend_on_the_character() -> None:
    game = shore_game()
    game.add_gauge(Gauge("grip", "Grip", lambda world, who: 5 + number(world, who, "warmth")))
    ada = join(Simulation(game, load(game.roots, game.types, game.rules)[0]))
    ada.type("take coat", "wear coat")
    assert most(ada.simulation.world, ada.entity, "grip") == 10
