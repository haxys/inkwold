"""Working the overnight at Station Eleven-Ninety, to every ending."""

from __future__ import annotations

from functools import lru_cache

import pytest

from engine.content.contentset import ContentSet
from engine.content.definitions import minutes
from engine.content.files import load
from engine.inputs import Say
from engine.simulation import Simulation
from games.dead_air import game
from games.dead_air.lines.tonight import Lines
from games.dead_air.shift import QUEST, Shift, due, elapsed
from games.dead_air.signal import Signal
from tests.support import Typist
from tests.walker import Walker, arrive, endings


@lru_cache
def content() -> ContentSet:
    loaded, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return loaded


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(game, content(), seed=3))


def board(p: Typist) -> Signal:
    return p.simulation.world.part(Signal)


def on_shift(p: Walker) -> None:
    p.type("in", "sign in", "north", "east")
    for sleeve in ("blue hour", "eighteen wheels", "very small", "river", "ashtabula", "grange"):
        assert "You take" in p.type(f"take {sleeve}")
    p.type("west", "west")
    assert p.place == "station.studio"


def until(p: Walker, minute: int, records: tuple[str, ...] = ()) -> str:
    """Work the board until a point in the shift, keeping something cued."""
    world, heard = p.simulation.world, ""
    rota = records or ("ashtabula", "grange", "blue hour", "eighteen wheels", "very small")
    turn = 0
    while world.part(Shift).running and elapsed(world) < minute:
        if p.place == "station.studio":
            for _ in range(2):
                if not board(p).cued or not board(p).record:
                    command = "cue" if board(p).record else "air"
                    heard += p.type(f"{command} {rota[turn % len(rota)]}")
                    turn += 1
        heard += p.wait(1)
    return heard


def test_a_night_can_simply_be_worked(ada: Walker) -> None:
    on_shift(ada)
    heard = until(ada, 400)
    ada.wait(5)
    assert ada.ending(QUEST) == "held"
    assert "The square button on the telephone lights up" in heard
    assert ada.simulation.world.clock == "06:05"
    assert board(ada).longest_quiet <= 3


def test_silence_loses_the_station(ada: Walker) -> None:
    on_shift(ada)
    heard = ada.wait(120)
    assert ada.ending(QUEST) == "dead air"
    assert "Is this on?" in heard
    assert "You're in my chair, honey." in heard


def test_the_breaker_ends_it(ada: Walker) -> None:
    on_shift(ada)
    until(ada, 61)
    ada.go("station.transmitter")
    ada.type("throw breaker")
    assert ada.ending(QUEST) == "cut"


def test_the_microphone_can_be_given_away(ada: Walker) -> None:
    on_shift(ada)
    until(ada, 345)
    ada.talk("station.midge", "It's your microphone", "Get up")
    assert ada.ending(QUEST) == "handed over"


def test_the_record_that_is_cued_is_that_one(ada: Walker) -> None:
    on_shift(ada)
    ada.go("station.library")
    ada.type("take all")
    ada.go("station.studio")
    ada.type("cue blue hour")
    assert "“Blue Hour" in ada.type("cue that record")


def test_she_can_be_told(ada: Walker) -> None:
    on_shift(ada)
    until(ada, 22)
    assert "Dolores is on the line" in ada.type("phone")
    ada.talk("town.dolores", "Something slow")
    ada.type("hang up")
    assert "turned a radio up" in ada.type("air blue hour") + ada.wait(2)
    ada.type("cue grange")
    ada.go("station.kitchen")
    ada.type("pour a coffee")
    ada.talk("station.ozzie")
    ada.go("station.vault")
    ada.type("take tin")
    ada.talk("station.lou", "Who's on the signal", "Then why")
    ada.go("station.studio")
    until(ada, 178)
    ada.go("station.newsroom")
    assert "HARROW DAM HAS FAILED" in ada.type("wire")
    ada.go("station.studio")
    until(ada, 201)
    assert "Ruth is on the line" in ada.type("phone")
    ada.talk("town.ruth", "You're Ruth", "Did anybody", "I might")
    ada.type("hang up")
    assert "April 11, 1961" in ada.type("cue tin")
    assert "The dam at Harrow has gone" in ada.type("air")
    ada.wait(5)
    assert ada.stage("station.who") == "known"
    ada.type("cue river")
    until(ada, 345)
    said = ada.talk("station.midge", "Then read it with me")
    assert "Then that's the news." in said
    assert "Ruth kept the coat" in said
    ada.wait(5)
    assert ada.ending(QUEST) == "signed off"
    assert ada.ending("station.who") == "told"


def test_every_ending_is_played_here(ada: Walker) -> None:
    assert endings(ada.simulation) == {
        (QUEST, "signed off"),
        (QUEST, "handed over"),
        (QUEST, "held"),
        (QUEST, "cut"),
        (QUEST, "dead air"),
        ("station.who", "told"),
        ("station.who", "untold"),
    }


def test_knowing_and_not_telling(ada: Walker) -> None:
    on_shift(ada)
    ada.entity.vars.update(knows_lou=True, knows_out=True, heard_tape=True)
    until(ada, 400)
    ada.wait(5)
    assert ada.ending("station.who") == "untold"


def test_a_live_voice_drives_it_back(ada: Walker) -> None:
    on_shift(ada)
    ada.wait(30)
    before = board(ada).strength
    ada.type("mic", "say Good morning, Harrow.")
    assert board(ada).strength < before
    assert "A live voice" in ada.type("board")


def test_the_whole_building_hears_the_air(ada: Walker) -> None:
    on_shift(ada)
    ben = arrive(ada.simulation, "Ben")
    ben.type("in", "sign in")
    ada.type("mic")
    heard = ada.simulation.apply(Say(player=ada.id, text="say Hello, Ben."))
    assert "On the air, Ada: Hello, Ben." in [d.line.plain for d in heard if d.to == ben.id]


def test_the_crew_share_an_ending(ada: Walker) -> None:
    on_shift(ada)
    ben = arrive(ada.simulation, "Ben")
    ben.type("in", "sign in")
    ada.wait(120)
    ben.wait(1)
    assert ben.ending(QUEST) == ada.ending(QUEST) == "dead air"


def test_another_night_starts_clean(ada: Walker) -> None:
    on_shift(ada)
    ada.wait(200)
    ada.go("station.lobby")
    ada.type("sign in")
    world = ada.simulation.world
    assert world.clock == "23:50"
    assert world.part(Shift).number == 2
    assert board(ada).strength < 20
    ada.wait(5)
    assert not world.part(Lines).strips
    assert ada.stage(QUEST) == "records"


def test_reading_an_old_warning_frightens_the_town(ada: Walker) -> None:
    on_shift(ada)
    until(ada, 178)
    ada.go("station.newsroom")
    ada.type("wire")
    ada.go("station.studio")
    assert "headlights start" in ada.type("broadcast harrow dam")


# --- The telephone ------------------------------------------------------------------------------


def test_a_caller_is_on_the_line_and_not_in_the_room(ada: Walker) -> None:
    on_shift(ada)
    until(ada, 30)
    assert "Dolores is on the line" in ada.type("phone")
    look = ada.type("look")
    assert "Dolores is on the line." in look
    assert "Dolores is here" not in look
    ada.wait(6)
    assert "way somewhere" not in ada.type("look")
    assert "still on the line" in ada.type("phone")


def test_the_last_caller_is_gone_when_she_comes(ada: Walker) -> None:
    on_shift(ada)
    until(ada, due(minutes("05:07")))
    assert "a small voice is on the line" in ada.type("phone").lower()
    until(ada, 342)
    look = ada.type("look")
    assert "The voice is here" in look
    assert "small voice" not in look
    assert "Nearly six" in ada.type("talk")


def test_nobody_new_starts_a_day_late(ada: Walker) -> None:
    world = ada.simulation.world
    ada.type("in")
    ada.wait(3)
    ada.type("sign in")
    assert world.day == 1
    ada.wait(20)
    assert world.day == 2


def test_the_morning_after_agrees_with_the_ending(ada: Walker) -> None:
    on_shift(ada)
    ada.entity.vars.update(read_harrow_dam=True, heard_tape=True, knows_out=True)
    until(ada, 345)
    ada.talk("station.midge", "Then read it with me")
    assert ada.ending(QUEST) == "signed off"
    assert "06:00" in ada.type("time")
    ada.go("station.lobby")
    assert "never the OUT" not in ada.type("read log")
    assert "Quiet, isn't it?" in ada.talk("station.ozzie")
    assert "another night" in ada.type("hint")
    assert "stopped raining" in ada.go("station.lot")


def test_two_minutes_of_quiet_are_forgiven_and_a_third_is_not(ada: Walker) -> None:
    on_shift(ada)
    signal = board(ada)
    signal.voice_until = 0
    signal.quiet_since, signal.strength = ada.simulation.world.tick, 10.0
    ada.wait(2)
    assert signal.strength == 10.0
    ada.wait(2)
    assert signal.strength > 10.0
