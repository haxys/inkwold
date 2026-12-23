"""Playing the bench world through the simulation, as a player would read it."""

from __future__ import annotations

import pytest

from engine.content.contentset import Change
from engine.inputs import Join, Leave, Say
from engine.play import lives
from engine.play.narration import from_way, toward
from engine.play.trips import LONGEST, PARTINGS, PATIENCE, set_out
from engine.text import pluralise
from engine.world.components import Journal
from engine.world.entity import Entity, changing
from tests.support import Typist, join, start


@pytest.fixture
def ada() -> Typist:
    return join(start())


def test_a_newcomer_sees_where_they_are(ada: Typist) -> None:
    text = "\n".join(line.plain for line in ada.lines)
    assert "Gate" in text
    assert "An iron gate" in text
    assert "north" in text
    assert "oil lamp" in text
    assert "2 pebbles" in text


@pytest.mark.parametrize(
    "said",
    ["take lamp", "get the oil lamp", "pick up lamp", "pick the lamp up", "please take the lantern",
     "I want to grab the light", "take lmap"],
)  # fmt: skip
def test_natural_ways_to_take_something(ada: Typist, said: str) -> None:
    assert "You take the oil lamp." in ada.type(said)


def test_directions_and_place_names_move(ada: Typist) -> None:
    ada.type("n")
    assert ada.place == "yard.shed"
    ada.type("go south")
    ada.type("walk to the shed")
    assert ada.place == "yard.shed"
    assert "can't go west" in ada.type("w")


def test_a_blocked_exit_says_why_and_opens_with_the_lamp(ada: Typist) -> None:
    ada.type("n")
    assert "Too dark" in ada.type("down")
    ada.type("s", "take lamp", "n", "d")
    assert ada.place == "yard.cellar"


def test_ambiguity_asks_and_accepts_a_word_or_number(ada: Typist) -> None:
    ada.type("n")
    asked = ada.type("take apple")
    assert "Which do you mean: a red apple or a green apple?" in asked
    assert "You take the green apple." in ada.type("green")
    ada.type("drop it")
    ada.type("take apple")
    assert "You take the red apple." in ada.type("1")


def test_ordinals_and_identical_things(ada: Typist) -> None:
    assert "You take the pebble." in ada.type("take second pebble")
    assert "You take the pebble." in ada.type("take pebble")


def test_a_typo_in_a_verb_is_suggested_and_yes_accepts(ada: Typist) -> None:
    assert "Did you mean take lamp?" in ada.type("tkae lamp")
    assert "You take the oil lamp." in ada.type("yes")


def test_a_typo_in_a_verb_that_content_gives_is_suggested_too(ada: Typist) -> None:
    assert "Did you mean ring bell?" in ada.type("rign bell")
    assert "The bell rings." in ada.type("yes")


def test_scenery_actions_and_conditional_text(ada: Typist) -> None:
    assert "Green at the edges" in ada.type("look at the bell")
    assert "still humming" not in ada.type("look")
    assert "The bell rings." in ada.type("ring the bell")
    assert "still humming" in ada.type("look")
    assert "The bell rings." in ada.type("strike bell")


def test_containers(ada: Typist) -> None:
    ada.type("take pebble", "n")
    assert "You put the pebble in the crate." in ada.type("put pebble in crate")
    assert "Inside: a pebble" in ada.type("look in crate")
    assert "You take the pebble from the crate." in ada.type("take pebble from crate")


def test_conversation_quest_and_consequence(ada: Typist) -> None:
    ada.type("n")
    assert "Morning, Ada." in ada.type("talk to wren")
    assert "Bring me a red apple" in ada.type("need help")
    assert "Wren wants a red apple" in ada.type("journal")
    ada.type("take red apple")
    said = ada.type("give apple to wren")
    assert "Oh, lovely." in said
    assert ada.entity.need(Journal).quests["yard.errand"].ending == "pleased"
    assert "Good apple" in ada.type("talk to wren")


def test_asking_about_things(ada: Typist) -> None:
    ada.type("n")
    assert "Four hundred and six" in ada.type("ask wren about the nails")
    assert "Couldn't say" in ada.type("ask wren about whales")


def test_two_players_hear_each_other() -> None:
    world = start()
    ada, bo = join(world, "Ada"), join(world, "Bo")
    bo.hear(world.apply(_say(ada, "say hello there")))
    assert bo.lines[-1].plain == "Ada says, “hello there”"
    ada.hear(world.apply(_say(bo, "whisper ada psst")))
    assert ada.lines[-1].plain == "Bo whispers to you, “psst”"


def _say(who: Typist, text: str) -> Say:
    return Say(player=who.id, text=text)


def test_leaving_and_returning_keeps_your_place_and_conversation(ada: Typist) -> None:
    ada.type("n", "talk to wren")
    ada.simulation.apply(Leave(player=ada.id))
    ada.simulation.apply(Join(name="Ada"))
    assert ada.place == "yard.shed"
    assert "Bring me a red apple" in ada.type("1")


def test_npcs_keep_hours_and_act_on_needs(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(60)
    holt = world.npc("yard.holt")
    wren = world.npc("yard.wren")
    assert holt is not None
    assert wren is not None
    assert holt.vars.get("fed") is True
    assert wren.place == "room/yard.shed"
    ada.wait(5 * 60)
    assert wren.place == "room/yard.lane"


def test_travel_walks_room_by_room(ada: Typist) -> None:
    ada.type("n", "s", "e")
    ada.type("travel to shed")
    assert ada.place == "yard.gate"
    ada.wait(2)
    assert ada.place == "yard.shed"


def test_help_finds_commands_and_topics(ada: Typist) -> None:
    assert "Pick something up" in ada.type("help take")
    assert "Getting around" in ada.type("help directions")
    assert "Talking to people" in ada.type("how do i talk to people")


def test_completion_offers_whole_lines(ada: Typist) -> None:
    parser = ada.simulation.game.parser
    world = ada.simulation.world
    assert "take oil lamp" in parser.complete(world, ada.entity, "take o")
    assert "take oil lamp" in parser.complete(world, ada.entity, "take la")
    assert "ring" in parser.complete(world, ada.entity, "ri")


def test_a_number_with_nothing_to_choose_says_so() -> None:
    assert "nothing to choose by number" in join(start()).type("3")


# --- What newcomers type ------------------------------------------------------------------------


def test_everything_of_one_kind_can_be_handled_at_once(ada: Typist) -> None:
    ada.type("take everything")
    assert "3" in ada.type("i") or "pebbles" in ada.type("i")
    dropped = ada.type("drop all pebbles")
    assert dropped.count("pebble") == 2
    assert "oil lamp" in ada.type("i")
    assert "pebble" in ada.type("take all the pebbles")


def test_the_other_one_may_be_the_last(ada: Typist) -> None:
    ada.type("take pebble", "take the other pebble")
    ada.type("drop pebble")
    assert "You take" in ada.type("take the other pebble")


def test_doing_two_things_says_which_went_wrong(ada: Typist) -> None:
    said = ada.type("take the anvil and go north")
    assert "“anvil”" in said
    assert ada.place == "yard.gate"


def test_a_misspelt_verb_still_says_what_is_missing(ada: Typist) -> None:
    assert "You don't see “counter” here" in ada.type("examin counter")


def test_ordinary_requests_are_understood(ada: Typist) -> None:
    ada.type("north")
    assert "Wren may have more to say" in ada.type("listen")
    assert "crate is empty" in ada.type("open the crate")
    assert "Gate" in ada.type("i'm lost")
    assert "Wren" in ada.type("who are you?")
    assert "south" in ada.type("where do i find the gate")
    ada.type("open south")
    assert ada.place == "yard.gate"


def test_talk_asks_whom_and_a_bare_name_answers(ada: Typist) -> None:
    ada.type("north")
    world = ada.simulation.world
    with changing():
        world.move(world.entities["npc/yard.holt"], "room/yard.shed")
    assert "Talk to whom?" in ada.type("talk")
    assert "Morning, Ada." in ada.type("wren")


def test_replies_go_when_the_other_person_does(ada: Typist) -> None:
    ada.type("north", "talk to wren")
    world = ada.simulation.world
    with changing():
        world.move(world.entities["npc/yard.wren"], "room/yard.lane")
    assert "Wren has gone" in ada.type("1")


def test_familiar_places_are_only_named_on_the_way(ada: Typist) -> None:
    ada.type("take lamp", "north", "down", "up", "south", "east")
    ada.wait(1)
    said = ada.type("travel to cellar") + ada.wait(5)
    assert ada.place == "yard.cellar"
    assert said.count("An iron gate") == 0
    assert "Gate." in said
    assert "Cold." in said


def test_stopping_on_the_way_shows_where_you_are(ada: Typist) -> None:
    ada.type("take lamp", "north", "down", "up", "south", "east")
    ada.type("travel to cellar")
    assert "An iron gate" in ada.type("stop")


@pytest.mark.parametrize(("asleep", "at", "seen"), [(False, "shed", True), (True, "shed", False)])
def test_habits_belong_to_people_who_are_awake(
    ada: Typist, monkeypatch: pytest.MonkeyPatch, asleep: bool, at: str, seen: bool
) -> None:
    monkeypatch.setattr(lives, "IDLE_PERCENT", 100)
    world = ada.simulation.world
    wren = {
        "name": "Wren",
        "description": "Here.",
        "home": "yard.shed",
        "routine": [{"from": "00:00", "at": "yard.shed", "asleep": asleep}],
        "idle": [{"does": "hums a tune", "at": f"yard.{at}"}, {"does": "waves", "at": "yard.lane"}],
    }
    world.content, problems = world.content.patched([Change("npc", "yard.wren", wren)])
    assert not problems
    ada.type("north")
    said = ada.wait(10)
    assert ("Wren hums a tune." in said) is seen
    assert "waves" not in said


def test_someone_heard_but_not_there_is_listed_as_the_content_says(ada: Typist) -> None:
    world = ada.simulation.world
    holt = {"name": "Dr. Holt", "description": "A voice.", "home": "yard.lane"}
    holt |= {"presence": "is on the line", "short": "Dr. Holt"}
    world.content, problems = world.content.patched([Change("npc", "yard.holt", holt)])
    assert not problems
    assert "Dr. Holt is on the line." in ada.type("east")
    assert world.short(world.entities["npc/yard.holt"]) == "Dr. Holt"


def test_a_hint_says_which_way_and_an_ending_what_next(ada: Typist) -> None:
    world = ada.simulation.world
    quest = {
        "name": "Cold",
        "summary": "Go down.",
        "begin": [{"at": "yard.gate"}],
        "stages": {
            "go": {
                "journal": "It is cold down there.",
                "hint": "Go and see.",
                "at": "yard.cellar",
                "advance": [{"when": {"at": "yard.lane"}, "to": "end"}],
            },
            "end": {"journal": "Done.", "ending": "done", "hint": "You could go again."},
        },
    }
    world.content, problems = world.content.patched([Change("quest", "yard.cold", quest)])
    assert not problems
    ada.wait(5)
    assert "Go and see. For Cellar, start by going north." in ada.type("hint")
    ada.type("east")
    assert "You could go again." in ada.type("hint")


def test_a_door_is_the_way_it_leads(ada: Typist) -> None:
    ada.type("east")
    assert "gate" in ada.type("open the door").lower()
    assert ada.place == "yard.gate"
    assert "Which" in ada.type("open the door")


def test_ways_that_are_bearings_take_no_article() -> None:
    assert (from_way("aft"), toward("aft")) == ("from aft", "aft")
    assert from_way("hatch") == "by the hatch"


# --- Company --------------------------------------------------------------------------------------


def called_away(ada: Typist) -> Entity:
    """Wren, deep in conversation, with somewhere else to be."""
    ada.type("north", "talk to wren")
    wren = ada.simulation.world.entities["npc/yard.wren"]
    set_out(ada.simulation.world, wren, "room/yard.lane", "")
    return wren


def test_people_wait_for_an_answer_and_then_say_goodbye(ada: Typist) -> None:
    wren = called_away(ada)
    said = ada.wait(PATIENCE - 1)
    assert wren.place == ada.entity.place
    assert "Wren says" not in said
    said = ada.wait(3)
    assert wren.place != ada.entity.place
    assert any(words in said for words in PARTINGS)
    assert said.index("Wren says") < said.index("Wren leaves")
    assert "Wren has gone" in ada.type("answer 1")


def test_answering_keeps_people_but_not_for_ever(ada: Typist) -> None:
    wren = called_away(ada)
    for _ in range(3):
        ada.wait(PATIENCE - 5)
        assert wren.place == ada.entity.place
        ada.type("talk to wren")
    ada.wait(LONGEST - 3 * (PATIENCE - 5) + 2)
    assert wren.place != ada.entity.place


def test_nobody_is_kept_by_someone_who_has_finished_or_gone(ada: Typist) -> None:
    wren = called_away(ada)
    ada.type("bye")
    said = ada.wait(3)
    assert wren.place != ada.entity.place
    assert "Wren says" not in said


def test_nobody_is_kept_by_someone_who_has_left_the_game(ada: Typist) -> None:
    wren = called_away(ada)
    ada.simulation.apply(Leave(player=ada.id))
    ada.wait(3)
    assert wren.place != ada.entity.place


@pytest.mark.parametrize(
    ("one", "several"),
    [
        ("iron knife", "iron knives"),
        ("grey wolf", "grey wolves"),
        ("pair of boots", "pairs of boots"),
        ("loaf of bread", "loaves of bread"),
        ("ferry", "ferries"),
        ("safe", "safes"),
        ("leaf", "leaves"),
        ("box", "boxes"),
    ],
)
def test_several_of_something(one: str, several: str) -> None:
    assert pluralise(one) == several
