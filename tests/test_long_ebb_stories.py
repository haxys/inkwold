"""Playing The Long Ebb's stories through, to every ending, by typing."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import pytest

from engine.content.contentset import ContentSet
from engine.content.definitions import Item, Npc, Quest, Room
from engine.content.files import load
from engine.inputs import Tick
from engine.play.minds import regard
from engine.play.projection import view
from engine.play.routes import next_way
from engine.simulation import Simulation
from engine.world.components import Memory
from engine.world.names import room_id
from games.long_ebb import game
from games.long_ebb.trade.purse import pay
from tests.walker import Walker, arrive, endings


@lru_cache
def content() -> ContentSet:
    loaded, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return loaded


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(game, content(), seed=11))


# --- The tutorial and the main story ----------------------------------------------------------


def tutorial(p: Walker, sense: str = "My ears") -> None:
    p.type("look at the map", "take crate", "down", "south")
    p.talk("landing.oda", "Hand over", sense, "What now?")
    p.go("lowtown.bakery")
    p.until("You buy", "buy bread")
    p.type("west", "west", "south", "recall")
    p.type("recall the first well")
    p.type("north")
    p.talk("lowtown.hob")
    p.type("ask hob about rumors")


def blank(p: Walker) -> None:
    p.go("works.glasshouse")
    p.until("You buy", "buy glass blank")


def to_the_moot(p: Walker, *crane: str) -> None:
    """From a schoolroom remark to knowing what is under the flats."""
    p.talk("lowtown.lune", "The sea getting deeper", "Who thanked you?")
    p.talk("hill.venn", "No tea", "Who told you to?")
    blank(p)
    p.go("hill.tide_office")
    p.type("cast eight hours")
    p.talk("hill.crane", "Tobias Reck", "What wall?", *crane)
    p.go("lowtown.chandlery")
    p.until("You buy", "buy lantern")
    p.go("deep.gate_floor")
    p.type("recall the only thing it remembers")
    assert p.stage("hill.owed") == "town"


def persuade(p: Walker, clause: str) -> None:
    """Stand in the hall, move a clause, and wait for hands to be counted."""
    p.go("hill.moot_hall")
    assert "stands on a bench" in p.type("hold up the glass")
    p.until("It needs a second", f"propose {clause}")
    p.wait(260)


def test_the_tutorial_teaches_and_ends(ada: Walker) -> None:
    tutorial(ada)
    assert ada.ending("landing.first_day") == "settled"


def test_the_town_can_open_the_door(ada: Walker) -> None:
    tutorial(ada)
    to_the_moot(ada, "You should tell them")
    ada.talk("hill.crane", "I've seen it. It's time.")
    persuade(ada, "open the door")
    assert ada.ending("hill.owed") == "the door is open"


def test_the_town_can_hold_the_sill(ada: Walker) -> None:
    pay(ada.entity, 30)
    to_the_moot(ada, "I'll tell them")
    persuade(ada, "hold the sill")
    assert ada.ending("hill.owed") == "the Sill holds"


def test_the_town_can_take_the_road(ada: Walker) -> None:
    pay(ada.entity, 30)
    to_the_moot(ada, "You should tell them")
    ada.talk("hill.crane", "I've seen it. It's time.")
    persuade(ada, "take the road")
    assert ada.ending("hill.owed") == "the town takes the road"


def test_a_latecomer_can_finish_a_story_the_town_has_settled(ada: Walker) -> None:
    pay(ada.entity, 30)
    to_the_moot(ada, "I'll tell them")
    persuade(ada, "hold the sill")
    ben = arrive(ada.simulation, "Ben")
    pay(ben.entity, 30)
    to_the_moot(ben, "I'll tell them")
    ben.talk("hill.fenn", "Put me down for holding")
    assert ben.ending("hill.owed") == "the Sill holds"


def test_nobody_can_propose_a_course_before_they_know(ada: Walker) -> None:
    ada.go("hill.moot_hall")
    assert "haven't seen it yourself" in ada.type("propose hold the sill")


def test_the_moot_can_be_told_everything(ada: Walker) -> None:
    pay(ada.entity, 30)
    to_the_moot(ada, "I'll tell them")
    assert "the Warden's part too" in ada.type("journal")
    ada.go("hill.moot_hall")
    assert "Nobody interrupts" in ada.type("tell the moot")
    world = ada.simulation.world
    hob = world.entities["npc/lowtown.hob"].need(Memory).claims.values()
    said = {(c.act, c.subject) for c in hob}
    assert ("common.warned", "npc/lowtown.sunniva") in said
    assert ("common.led_astray", "npc/lowtown.sunniva") not in said
    assert "Tell the moot" not in str(view(world, ada.entity)["place"]["actions"])


def test_the_warden_does_not_confess_in_front_of_the_hall(ada: Walker) -> None:
    pay(ada.entity, 30)
    ada.talk("lowtown.lune", "The sea getting deeper", "Who thanked you?")
    ada.talk("hill.venn", "No tea", "Who told you to?")
    ada.go("hill.tide_office")
    ada.type("recall eight hours")
    crane = ada.simulation.world.entities["npc/hill.crane"]
    while crane.place != "room/hill.moot_hall":
        ada.wait(5)
    assert "shutter" in ada.talk("hill.crane", "Tobias Reck")


def test_the_red_samphire_is_where_the_doctor_says(ada: Walker) -> None:
    ada.talk("hill.pike")
    for _ in range(3):
        ada.wait(720)
        ada.go("flats.eelgrass")
        ada.type("gather samphire")
        if "red samphire" in ada.type("inventory"):
            return
    raise AssertionError("never found any")


def test_hints_follow_what_has_been_done(ada: Walker) -> None:
    pay(ada.entity, 30)
    ada.talk("lowtown.lune", "The sea getting deeper", "Who thanked you?")
    assert "For Tide Office, start by going" in ada.type("hint owed")


# --- Everything else --------------------------------------------------------------------------


def chalk(p: Walker) -> None:
    p.talk("lowtown.grete", "Who says", "Let me find out")
    blank(p)
    p.go("works.cullet_yard")
    p.type("recall something in the sacks")


def exposed(p: Walker) -> None:
    chalk(p)
    p.type("cast something in the sacks")
    p.talk("lowtown.grete", "Chalk.", "Cal Roe")


def mended(p: Walker) -> None:
    chalk(p)
    p.talk("works.cal", "Stop now")
    p.talk("lowtown.grete", "Chalk.", "It's stopped")


def hushed(p: Walker) -> None:
    chalk(p)
    p.talk("works.cal", "I could forget it")
    p.wait(6)


def gate(p: Walker) -> None:
    p.talk("lowtown.pip", "You're Sunniva's?", "I don't believe")
    blank(p)
    p.go("lowtown.low_gate")
    p.type("recall a quarrel at the gate", "cast a quarrel at the gate")


def cleared(p: Walker) -> None:
    gate(p)
    p.find("hill.reck")
    p.type("show cast to magda")


def kept(p: Walker) -> None:
    gate(p)
    p.talk("lowtown.sunniva", "It's yours")


def lens(p: Walker) -> None:
    p.talk("works.ivo", "What's that", "I'll fetch it")
    p.until("You buy", "buy jar of kelp ash")
    p.go("flats.sand_ribs")
    p.type("gather white sand", "gather clear sand")
    p.talk("works.ivo", "Hand over")


def ivos(p: Walker) -> None:
    lens(p)
    p.talk("works.ivo", "Put your mark")


def wrens(p: Walker) -> None:
    lens(p)
    p.go("works.cooling_room")
    p.type("recall a clear disc")
    p.talk("works.ivo", "It's Wren's glass")


def both_marks(p: Walker) -> None:
    lens(p)
    p.talk("works.ivo", "Why not both")


def bright(p: Walker) -> None:
    ivos(p)
    p.talk("flats.edda", "Light it")


def low(p: Walker) -> None:
    wrens(p)
    p.talk("flats.edda", "Why would anyone", "Keep it low")


def samphire(p: Walker, room: str) -> None:
    p.go(room)
    p.until("You take", "take samphire")


def one_dose(p: Walker, *reply: str) -> None:
    p.talk("hill.pike", "What for?", "I'll go")
    samphire(p, "flats.eelgrass")
    p.talk("hill.pike", *reply)


def both_live(p: Walker) -> None:
    one_dose(p, "Neither yet")
    samphire(p, "flats.drowned_orchard")
    p.talk("hill.pike", "Here.")


def too_late(p: Walker) -> None:
    one_dose(p, "Neither yet")
    p.wait(1450)


def letter(p: Walker) -> None:
    p.talk("lowtown.perrin", "Hold it for a while", "Is there something", "I'll take it")


def log(p: Walker) -> None:
    p.talk("hill.tobit", "What do you want most?")
    p.go("flats.mussel_beds")
    p.type("take page", "gather mussels")
    p.go("wreck.engine_room")
    p.type("take page")
    p.find("wreck.ballast")
    p.type("give mussels to ballast")
    p.wait(6)


def bell(p: Walker) -> None:
    p.talk("hill.fenn", "WHAT HAPPENED")
    p.talk("wreck.kit", "Fenn. They'd like")


Steps = Callable[[Walker], object]


def then(*steps: Steps) -> Steps:
    def play(p: Walker) -> None:
        for step in steps:
            step(p)

    return play


def talk(npc: str, *replies: str) -> Steps:
    return lambda p: p.talk(npc, *replies)


def typing(command: str) -> Steps:
    return lambda p: p.type(command)


ROUTES: dict[tuple[str, str], Steps] = {
    ("landing.first_day", "settled"): tutorial,
    ("lowtown.short_weight", "exposed"): exposed,
    ("lowtown.short_weight", "mended"): mended,
    ("lowtown.short_weight", "hushed"): hushed,
    ("lowtown.good_name", "cleared"): cleared,
    ("lowtown.good_name", "kept"): kept,
    ("works.clear_glass", "ivo's mark"): ivos,
    ("works.clear_glass", "wren's mark"): wrens,
    ("works.clear_glass", "both marks"): both_marks,
    ("flats.lamp", "bright"): bright,
    ("flats.lamp", "low"): low,
    ("hill.fever", "the child"): lambda p: one_dose(p, "The child."),
    ("hill.fever", "the old man"): lambda p: one_dose(p, "Gar."),
    ("hill.fever", "both"): both_live,
    ("hill.fever", "too late"): too_late,
    ("wreck.old_letter", "delivered"): then(letter, talk("wreck.maar", "Forty years")),
    ("wreck.old_letter", "told"): then(
        letter, typing("read letter"), talk("wreck.maar", "He closed the gate")
    ),
    ("wreck.old_letter", "withheld"): then(letter, talk("wreck.maar", "It's nothing")),
    ("wreck.last_log", "archived"): then(log, talk("hill.tobit", "It belongs")),
    ("wreck.last_log", "returned"): then(log, talk("wreck.maar", "It's yours")),
    ("wreck.last_log", "copied"): then(
        log, talk("wreck.maar", "Tobit wants it", "Lisbet could copy")
    ),
    ("wreck.clapper", "rung"): then(bell, typing("1"), talk("hill.fenn", "Ring it by")),
    ("wreck.clapper", "sold"): then(
        bell, typing("1"), talk("lowtown.dov", "What would you give", "Sold.")
    ),
    ("wreck.clapper", "kept"): then(bell, typing("2")),
}
MAIN = {
    ("hill.owed", "the Sill holds"),
    ("hill.owed", "the door is open"),
    ("hill.owed", "the town takes the road"),
}


@pytest.mark.parametrize(("quest", "ending"), ROUTES, ids=lambda v: v.replace(" ", "-"))
def test_every_ending_can_be_reached(ada: Walker, quest: str, ending: str) -> None:
    ROUTES[quest, ending](ada)
    assert ada.ending(quest) == ending, f"stopped at {ada.stage(quest)!r}"


def test_no_ending_is_promised_without_a_way_to_it(ada: Walker) -> None:
    assert endings(ada.simulation) == set(ROUTES) | MAIN


def test_choices_leave_marks_on_people(ada: Walker) -> None:
    world = ada.simulation.world
    hushed(ada)
    bettany = world.npc("works.bettany")
    assert bettany
    assert regard(world, bettany, ada.entity) <= -40


# --- The size and soundness of the world ------------------------------------------------------


def test_the_world_is_as_big_as_promised() -> None:
    found = content()
    assert len(found.all(Room)) >= 60
    assert len(found.all(Npc)) >= 25
    assert len(found.all(Item)) >= 60
    chosen = [
        q for q in found.all(Quest).values() if sum(bool(s.ending) for s in q.stages.values()) > 1
    ]
    assert len(chosen) >= 8


def test_nothing_is_written_twice() -> None:
    found = content()
    texts = [
        [room.description[0].text for room in found.all(Room).values()],
        [npc.description[0].text for npc in found.all(Npc).values()],
        [item.description[0].text for item in found.all(Item).values()],
    ]
    for written in texts:
        assert len(set(written)) == len(written)


def test_every_room_can_be_walked_to_and_from() -> None:
    world = Simulation(game, content()).world
    start = room_id(game.settings.start_room)
    for ref in content().all(Room):
        if room_id(ref) != start:
            assert next_way(world, start, room_id(ref)), f"no way to {ref}"
            assert next_way(world, room_id(ref), start), f"no way back from {ref}"


def test_the_town_feeds_itself_for_a_week() -> None:
    simulation = Simulation(game, content(), seed=2)
    for _ in range(1440 * 7):
        simulation.apply(Tick())
    world = simulation.world
    assert not [world.name(n) for n in world.of_kind("npc") if n.vars.get("hungry")]


def test_what_is_carried_is_measured_in_pounds(ada: Walker) -> None:
    world, me = ada.simulation.world, ada.id
    ada.type("take crate")
    assert "3 of the 12 lb you can carry" in ada.type("inventory")
    assert "About 3 lb to carry." in ada.type("look at crate")
    held = view(world, ada.entity)["inventory"]
    assert (held["used"], held["capacity"], held["unit"]) == (3, 12, "lb")
    assert held["items"][0]["role"] == "3 lb"
    world.spawn("landing.settlers_ticket", me)
    assert "Next to nothing to carry." in ada.type("look at ticket")
    for _ in range(2):
        world.spawn("common.flour", me)
    world.spawn("common.salt", ada.entity.place or "")
    said = ada.type("take salt")
    assert "This is 2 lb, and you have room for 1 lb." in said


def test_a_satchel_carries_more_and_is_missed(ada: Walker) -> None:
    world, me = ada.simulation.world, ada.entity
    pay(me, 200)
    ada.go("lowtown.chandlery")
    ada.until("satchel", "wares")
    for _ in range(3):
        world.spawn("common.flour", me.id)
    assert "You buy a canvas satchel" in ada.until(
        "You buy", "buy satchel"
    )  # It makes room for itself.
    world.spawn("common.bread", me.id)
    assert view(world, me)["inventory"]["capacity"] == 22
    assert "14 of the 22 lb" in ada.type("inventory")
    assert "10 lb more" in ada.type("look at satchel")
    assert "couldn't carry the rest without" in ada.type("drop satchel")
    assert "couldn't carry the rest without" in ada.type("sell satchel")
    assert "You put the sack of flour in the canvas satchel." in ada.type("put flour in satchel")
    assert "5 lb, 1 thing inside" in str(view(world, me)["inventory"])
    assert "Empty it first" in ada.type("drop flour", "drop flour", "sell satchel")
    assert "You set the sack of flour down" in ada.type("drop flour")  # Straight out of the bag.
    assert "You sell a canvas satchel" in ada.type("sell satchel")
    assert view(world, me)["inventory"]["capacity"] == 12


def test_two_bags_are_no_better_than_the_best(ada: Walker) -> None:
    world, me = ada.simulation.world, ada.entity
    for bag in ("satchel", "carrying_frame"):
        world.spawn(f"common.{bag}", me.id)
    assert view(world, me)["inventory"]["capacity"] == 40
    ada.type("put satchel in frame")
    assert "won't fit inside itself" in ada.type("put frame in satchel")
    for _ in range(9):
        world.spawn("common.flour", me.id)
    ada.type("drop all")
    assert not world.items(me.id)
