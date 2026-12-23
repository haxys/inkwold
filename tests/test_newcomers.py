"""What people type when nobody has told them what works.

Most of these lines come from a reviewer who had never seen either game.
"""

from __future__ import annotations

import re

import pytest

from engine.content.definitions import Item, Quest, Room
from engine.play.parsing.reader import Reader
from engine.play.parsing.words import score
from engine.simulation import Simulation
from engine.world.components import Explored
from engine.world.names import room_id
from games import dead_air, long_ebb
from games.dead_air.signal import Signal
from games.long_ebb.salt.moments import moments
from tests.cairn import cairnhold
from tests.support import Typist, join, start
from tests.test_dead_air import content as radio
from tests.test_long_ebb_stories import content, tutorial
from tests.walker import Walker, arrive


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(long_ebb.game, content(), seed=11))


@pytest.fixture
def host() -> Walker:
    return arrive(Simulation(dead_air.game, radio(), seed=3))


@pytest.fixture
def bea() -> Typist:
    return join(start(), "Bea")


# --- Things that a story needs ----------------------------------------------------------------


def test_every_newcomer_finds_a_crate(ada: Walker) -> None:
    ben = arrive(ada.simulation, "Ben")
    assert "You take" in ada.type("take crate")
    assert "no “crate”" in ada.type("take crate")
    tutorial(ben)
    assert ben.ending("landing.first_day") == "settled"


def test_no_story_runs_out_of_what_it_needs(ada: Walker) -> None:
    """A thing that only one person can ever hold must not be what a quest waits for."""
    world = ada.simulation.world
    wanted = {i for i in world.content.all(Item) if i.startswith("wreck.log_page")}
    for ref in wanted - {"wreck.log_page_three"}:
        room = next(
            r for r, d in world.content.all(Room).items() if ref in [s.item for s in d.stock]
        )
        for name in ("Cy", "Di"):
            player = join(ada.simulation, name).entity
            world.move(player, room_id(room))
            typist = Typist(ada.simulation, name)
            assert "You take" in typist.type(f"take {world.content.need(Item, ref).name}")


@pytest.mark.parametrize("words", ["give crate to oda", "hand oda the crate"])
def test_giving_does_what_the_conversation_would(ada: Walker, words: str) -> None:
    ada.type("take crate", "down", "south")
    assert "which is yours" in ada.type(words).lower()
    assert ada.stage("landing.first_day") == "sense"


def test_nobody_swallows_something_they_have_no_use_for_yet(ada: Walker) -> None:
    ada.type("take crate")
    assert "keep" in ada.type("give crate to tam").lower()
    assert "crate" in ada.type("inventory")


def test_giving_part_of_what_is_wanted_keeps_it(ada: Walker) -> None:
    world = ada.simulation.world
    ada.talk("works.ivo", "What's that", "I'll fetch it")
    world.spawn("common.sand", ada.id)
    assert "Two sand" in ada.type("give sand to ivo")
    assert "sand" in ada.type("inventory")
    world.spawn("common.sand", ada.id)
    world.spawn("common.ash", ada.id)
    ada.type("give sand to ivo")
    assert ada.stage("works.clear_glass") == "credit"


# --- Suggestions ------------------------------------------------------------------------------

NONSENSE = [
    "eat mussels", "unlock door", "what does that mean", "swim", "drink water", "open bottle",
    "wave at tam", "xyzzy", "smell the salt bags", "fly north", "take map",
]  # fmt: skip


@pytest.mark.parametrize("words", NONSENSE)
def test_a_suggestion_is_new_and_would_work(ada: Walker, words: str) -> None:
    ada.simulation.world.spawn("common.mussels", ada.id)
    ada.type(words)
    parser, world = ada.simulation.game.parser, ada.simulation.world
    for line in ada.lines[-3:]:
        for span in line.spans:
            if line.kind == "misread" and span.get("cmd"):
                assert span["cmd"] != words
                reading = parser.read(world, ada.entity, str(span["cmd"]))
                assert type(reading).__name__ in ("Ready", "ReadyAction", "Ask"), span


def test_a_verb_that_does_not_apply_says_what_would(ada: Walker) -> None:
    ada.simulation.world.spawn("common.mussels", ada.id)
    said = ada.type("polish mussels")
    assert "string of mussels" in said
    assert "look at" in said
    said = ada.type("open mussels")
    assert "can't open the string of mussels" in said
    assert "eat" in said


def test_numbers_belong_to_the_conversation(ada: Walker) -> None:
    ada.type("take crate", "down", "south", "talk to oda", "1")
    ada.type("what does that mean", "lokk")
    ada.type("2")
    assert ada.entity.vars["sense"] == "eye"


def test_the_words_of_a_reply_choose_it_whatever_else_they_mean(ada: Walker) -> None:
    ada.type("take crate", "down", "south", "give crate to oda", "2")
    assert "Now you eat" in ada.type("what now?")


def test_goodbye_ends_a_conversation_and_not_the_visit(ada: Walker) -> None:
    ada.type("talk to tam")
    assert "conversation" in ada.type("bye")
    assert "quit" in ada.type("bye")
    assert ada.entity in ada.simulation.world.players()


# --- Ordinary ways to say things --------------------------------------------------------------


def test_where_is_someone(ada: Walker) -> None:
    assert "Tam" in ada.type("where is tam")
    assert "here" in ada.type("where is tam")
    assert "haven't" in ada.type("where is oda")
    ada.type("down", "south", "south")
    assert "Weighhouse" in ada.type("where is oda?")
    assert "north" in ada.type("where is the weighhouse")


def test_going_back(bea: Typist) -> None:
    assert "nowhere" in bea.type("go back").lower()
    bea.type("north", "go back")
    assert bea.place == "yard.gate"
    bea.type("back")
    assert bea.place == "yard.shed"


def test_an_exit_can_be_named_by_its_label(ada: Walker) -> None:
    ada.type("get off the cart")
    assert ada.place == "landing.roadhead"


def test_several_things_at_once(bea: Typist) -> None:
    bea.type("north", "take red apple and green apple")
    assert "red apple" in bea.type("i")
    assert "green apple" in bea.type("i")
    bea.type("put red apple, green apple in crate")
    assert "Inside" in bea.type("look at crate")
    bea.type("south and take lamp")
    assert bea.place == "yard.gate"
    assert "oil lamp" in bea.type("i")


def test_directions_can_be_strung_together(ada: Walker) -> None:
    said = ada.type("down and south, then look")
    assert ada.place == "landing.weighhouse"
    assert said.index("Roadhead") < said.index("Weighhouse")


def test_a_list_stops_at_the_first_thing_that_makes_no_sense(bea: Typist) -> None:
    said = bea.type("take lamp and florble")
    assert "You take" in said
    assert "florble" in said


def test_following_someone(bea: Typist) -> None:
    cal = join(bea.simulation, "Cal")
    assert "follow" in bea.type("follow cal")
    cal.type("north")
    assert bea.place == "yard.shed"
    bea.type("stop")
    cal.type("south")
    assert bea.place == "yard.shed"


@pytest.mark.parametrize("words", ["what now", "what should i do now?", "what do i do", "hint"])
def test_asking_what_to_do(ada: Walker, words: str) -> None:
    assert "A Place at the Table" in ada.type(words)


def test_hints_know_what_you_hold(ada: Walker) -> None:
    assert "take crate" in ada.type("hint")
    ada.type("take crate")
    assert "take crate" not in ada.type("hint")


def test_there_is_somewhere_to_go_after_the_tutorial(ada: Walker) -> None:
    tutorial(ada)
    ada.entity.vars.clear()
    said = ada.type("what now")
    assert "nothing on your mind" not in said.lower()
    world = ada.simulation.world
    assert any(q.lead and q.lead in said for q in world.content.all(Quest).values())


def test_news_can_be_asked_for(ada: Walker) -> None:
    ada.find("lowtown.hob")
    assert "Hob" in ada.type("any news?")


def test_every_button_works_when_its_words_are_typed(ada: Walker) -> None:
    others = [Simulation(dead_air.game, radio(), seed=3), Simulation(*cairnhold(), seed=3)]
    for player in (ada, *[arrive(simulation, "Ben") for simulation in others]):
        world = player.simulation.world
        for ref in list(world.content.all(Room)):
            world.move(player.entity, room_id(ref))
            for _, verb, action in list(Reader(world, player.entity).actions()):
                if action.label:
                    reading = player.simulation.game.parser.read(world, player.entity, action.label)
                    assert getattr(reading, "verb", "") == verb, action.label


# --- Water ------------------------------------------------------------------------------------


def high_water(p: Walker, room: str = "landing.causeway") -> None:
    for _ in range(1500):
        if long_ebb.tide.is_flooded(p.simulation.world, room_id(room)):
            return
        p.wait(1)
    raise AssertionError("the tide never came")


def test_the_time_and_the_tide(ada: Walker) -> None:
    assert "flats are safe" in ada.type("time")
    for words in ("tide", "when is low tide", "when is high tide?"):
        assert re.search(r"[Ll]ow water", ada.type(words))


def test_a_flooded_way_says_so(ada: Walker) -> None:
    ada.go("lowtown.market")
    high_water(ada)
    said = ada.type("look")
    assert re.search(r"north \([^)]*closed", said), said
    assert "closed" in ada.type("exits")
    assert "another for" not in ada.type("time")


def test_travel_stops_before_danger(ada: Walker) -> None:
    ada.entity.need(Explored).rooms.update(
        {room_id(r): 0 for r in ("flats.shell_road", "flats.first_marker")}
    )
    ada.go("lowtown.low_gate")
    for _ in range(1500):
        if ada.simulation.world.clock == "22:00":
            break
        ada.wait(1)
    said = ada.type("travel to first marker")
    assert ada.place == "lowtown.low_gate"
    assert "Night Gate" in said
    ada.type("go to the shell road")


# --- What is said and shown -------------------------------------------------------------------


def test_a_ticket_has_your_name_on_it(ada: Walker) -> None:
    ada.simulation.world.spawn("landing.settlers_ticket", ada.id)
    assert "Ada is written down" in ada.type("read ticket")


def test_the_truth_can_be_told(ada: Walker) -> None:
    world = ada.simulation.world
    world.move(ada.entity, room_id("lowtown.low_gate"))
    listed = ada.type("recall")
    number = next(
        i
        for i, moment in enumerate(moments(world, ada.entity, Reader(world, ada.entity).here), 1)
        if moment.claim and "sunniva" in moment.claim.subject
    )
    assert listed
    ada.type(f"recall {number}")
    assert "Sunniva" in ada.type("rumors")


def test_goods_are_counted_properly(ada: Walker) -> None:
    ada.go("lowtown.bakery")
    ada.entity.vars["tallies"] = 50
    ada.until("You buy", "buy bread")
    assert "the loaf of bread" in ada.type("look at bread")
    assert "don't deal in loaf" not in ada.type("sell bread")


def test_a_misread_look_does_not_repeat_its_preposition(ada: Walker) -> None:
    assert "“florble”" in ada.type("look at florble")


# --- Cairnhold --------------------------------------------------------------------------------


@pytest.fixture
def wren() -> Walker:
    traveller = arrive(Simulation(*cairnhold(), seed=3), "Wren")
    traveller.wait(6)
    return traveller


@pytest.mark.parametrize(
    ("words", "answer"),
    [
        ("money", "You have 10 silver"),
        ("how much silver do I have?", "You have 10 silver"),
        ("level up", "To choose"),
        ("rest", "nothing wrong with you"),
        ("ask ide about work", "Take it on"),
        ("any work?", "Take it on"),
    ],
)
def test_ordinary_words_in_cairnhold(wren: Walker, words: str, answer: str) -> None:
    assert answer in wren.type(words)


def test_a_sword_can_be_drawn_and_sheathed(wren: Walker) -> None:
    wren.type("take sword")
    assert "in hand" in wren.type("draw sword")
    assert "away" in wren.type("sheathe sword")


def test_you_can_run_from_a_wolf(wren: Walker) -> None:
    wren.type("north", "east", "attack wolf")
    assert wren.place == "pass.thicket"
    wren.type("flee")
    assert wren.place == "pass.road"


# --- Dead Air ---------------------------------------------------------------------------------


def test_records_are_recognised_as_records(host: Walker) -> None:
    host.type("in", "sign in", "north", "east", "take blue hour", "take grange", "west", "west")
    assert "Which" in host.type("play a record")
    host.type("cue blue hour")
    said = host.lines[-1].plain
    assert "air" in said.lower()
    assert "nothing is playing" in said.lower()
    host.type("play it")
    assert host.simulation.world.part(Signal).record
    assert "cord" in host.type("look at phone")


def test_links_to_people_who_have_left_name_them(ada: Walker) -> None:
    ada.type("take crate", "down", "south", "talk to oda")
    world = ada.simulation.world
    oda = next(e for e in world.of_kind("npc") if e.place == ada.entity.place)
    world.move(oda, "room/landing.roadhead")
    assert "Oda Finch has gone" in ada.type("answer 1")
    assert "Oda Finch has gone" in ada.type("1")
    for verb in ("look", "talk to"):
        said = ada.type(f"{verb} #{oda.id}")
        assert "Oda Finch isn't here any more." in said
        assert "#" not in said
    crate = next(i for i in world.items(ada.id))
    world.move(crate, "room/landing.roadhead")
    assert "The crate marked OPEN AT ONCE isn't here any more." in ada.type(f"drop #{crate.id}")
    assert "#" not in ada.type("travel to #room/deep.gate_floor")
    assert "#" not in ada.type("take #item/99999")


@pytest.mark.parametrize(
    ("many", "one"),
    [("knives", "knife"), ("berries", "berry"), ("boxes", "box"), ("staves", "staff")],
)
def test_a_plural_names_what_there_is_several_of(many: str, one: str) -> None:
    assert score([many], [one], False) > 0
