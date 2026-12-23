"""The Long Ebb's own systems, on a small quay built to exercise them."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.game import Game
from engine.play.minds import regard, shift_regard
from engine.simulation import Simulation
from engine.world.components import Claim, Memory
from engine.world.entity import Entity
from engine.world.events import Hour
from engine.world.world import World
from games.long_ebb import build
from games.long_ebb.compact.clauses import Compact, adopt, measure
from games.long_ebb.deeds import do, tell
from games.long_ebb.rumor.asking import person_named
from games.long_ebb.rumor.beliefs import believe, fade
from games.long_ebb.rumor.spreading import retell
from games.long_ebb.tide import is_flooded, level_at, minutes_until
from games.long_ebb.trade.counter import FUND
from games.long_ebb.trade.hauling import haul
from games.long_ebb.trade.prices import offer, price
from games.long_ebb.trade.purse import pay, purse
from games.long_ebb.trade.stock import shelf
from tests.support import Typist, join

BREAD, FLOUR = "common.bread", "common.flour"


@lru_cache
def quay() -> tuple[Game, ContentSet]:
    game = build(Path(__file__).parent / "quay", "quay.square")
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return game, content


@pytest.fixture
def ada() -> Typist:
    player = join(Simulation(*quay(), seed=3))
    pay(player.entity, 100)
    return player


def npc(world: World, name: str) -> Entity:
    found = world.npc(f"quay.{name}")
    assert found
    return found


def wait_for_water(player: Typist, under: bool) -> None:
    world = player.simulation.world
    for _ in range(800):
        if is_flooded(world, "room/quay.flat") is under:
            return
        player.wait(1)
    raise AssertionError("the tide never turned")


# --- Tide -------------------------------------------------------------------------------------


@given(st.integers(0, 100_000), st.integers(0, 20))
def test_the_water_stays_between_dry_and_full(minute: int, rise: int) -> None:
    world = Simulation(*quay()).world
    world.state.vars["sea_rise"] = rise
    assert 0 <= level_at(world, minute) <= 1


def test_low_ground_warns_then_floods_and_carries_people_out(ada: Typist) -> None:
    ada.type("south")
    heard = ""
    while ada.place == "quay.flat":
        heard += ada.wait(1) + "\n"
    assert heard.index("shines") < heard.index("Leave now") < heard.index("carries you in")
    assert not is_flooded(ada.simulation.world, f"room/{ada.place}")


def test_a_flooded_way_is_closed_and_says_for_how_long(ada: Typist) -> None:
    wait_for_water(ada, under=True)
    assert "under water" in ada.type("south")
    assert ada.place == "quay.square"
    wait_for_water(ada, under=False)
    ada.type("south")
    assert ada.place == "quay.flat"


def test_the_tide_takes_bulky_things_to_the_wrack_line_but_not_keepsakes(ada: Typist) -> None:
    world = ada.simulation.world
    chest, locket = (world.spawn(i, ada.id) for i in ("common.chest", "common.locket"))
    ada.type("south")
    while ada.place == "quay.flat":
        ada.wait(1)
    assert chest.place == "room/quay.shore"
    assert locket.place == ada.id


def test_falling_water_leaves_things_to_find(ada: Typist) -> None:
    wait_for_water(ada, under=True)
    wait_for_water(ada, under=False)
    flat = ada.simulation.world.items("room/quay.flat")
    assert [i.proto for i in flat if i.proto == "common.cork"]


def test_a_risen_sea_leaves_less_dry_time() -> None:
    world = Simulation(*quay()).world
    before = minutes_until(world, 0.6, above=True)
    world.state.vars["sea_rise"] = 15
    assert minutes_until(world, 0.6, above=True) < before


# --- Salt -------------------------------------------------------------------------------------


def test_the_salt_replays_what_was_said_to_someone_who_was_not_there(ada: Typist) -> None:
    ada.type("say The bell is cracked.")
    ada.type("north")
    ben = join(ada.simulation, "Ben")
    assert "Ada" in ben.type("recall")
    assert "The bell is cracked" in ben.type("recall 1")


def test_a_moment_can_be_named_by_small_words_in_it(ada: Typist) -> None:
    ada.type("say Hold that end.", "recall")
    assert "The salt whitens" in ada.type("recall hold that end")


def test_whispers_stay_out_of_the_salt(ada: Typist) -> None:
    ada.type("whisper anna the key is under the stone")
    assert "key" not in ada.type("recall")


def test_old_salt_needs_a_practised_eye(ada: Typist) -> None:
    ada.type("east")
    assert "older" not in ada.type("recall")
    ada.entity.vars["sense"] = "eye"
    assert "older" in ada.type("recall")


def test_a_cast_uses_a_blank_and_keeps_the_moment(ada: Typist) -> None:
    ada.type("east")
    assert "need a glass blank" in ada.type("cast 1")
    ada.type("west", "buy glass blank", "east", "cast hands in the flour")
    assert "Bo lifts a sack" in ada.type("look at cast")
    assert "glass blank" not in ada.type("inventory")


# --- Rumors -----------------------------------------------------------------------------------


def test_showing_the_truth_clears_the_wrongly_blamed(ada: Typist) -> None:
    world = ada.simulation.world
    anna, bo, cobb = (npc(world, n) for n in ("anna", "bo", "cobb"))
    blamed, trusted = regard(world, anna, cobb), regard(world, anna, bo)
    ada.type("buy blank", "east", "cast hands", "west")
    assert "unfair to Cobb" in ada.type("show cast to anna")
    assert regard(world, anna, cobb) > blamed
    assert regard(world, anna, bo) < trusted
    assert [c.subject for c in anna.need(Memory).claims.values()] == [bo.id]


def test_people_are_told_apart_by_as_much_of_their_name_as_is_given(ada: Typist) -> None:
    world = ada.simulation.world
    named = {"bo": "Bettany Roe", "cobb": "Cal Roe", "dell": "Dr. Dell Pike"}
    for ref, name in named.items():
        npc(world, ref).name = name
    asked = person_named(world, {"cal", "roe"})
    assert asked is npc(world, "cobb")
    assert person_named(world, {"pike"}) is npc(world, "dell")
    assert person_named(world, {"nobody"}) is None


def test_whoever_was_wronged_is_spoken_well_of_afterwards(ada: Typist) -> None:
    ada.type("buy blank", "east", "cast hands", "west", "show cast to anna")
    assert "Cobb's all right." in ada.type("ask anna about cobb")


def test_the_salt_can_be_answered_by_number(ada: Typist) -> None:
    ada.type("say The bell is cracked.", "recall")
    assert "The salt whitens" in ada.type("1")


def test_everything_a_shop_takes_can_be_sold_at_once(ada: Typist) -> None:
    ada.type("buy 2 bread")
    assert "You sell" in ada.type("sell bread to anna")
    said = ada.type("sell all")
    assert "You sell a loaf" in said
    assert "nothing they deal in" in ada.type("sell all")


def test_forgetting_a_claim_undoes_exactly_what_it_did(ada: Typist) -> None:
    from games.long_ebb.rumor.beliefs import doubt

    world = ada.simulation.world
    anna, bo = npc(world, "anna"), npc(world, "bo")
    before = regard(world, anna, bo)
    do(world, bo, "common.took", BREAD, world.room("quay.square"))
    world.settle()
    claim = next(c for c in anna.need(Memory).claims.values() if c.subject == bo.id)
    recalled = replace(claim, id="claim/x", root="claim/x")
    assert believe(world, anna, recalled)
    assert regard(world, anna, bo) < before
    doubt(world, anna, recalled)
    assert regard(world, anna, bo) == before


@given(st.integers(1, 100), st.integers(0, 10_000))
def test_a_retelling_is_never_surer_than_its_source(confidence: int, seed: int) -> None:
    world = Simulation(*quay(), seed=seed).world
    anna, bo = npc(world, "anna"), npc(world, "bo")
    claim = replace(next(iter(anna.need(Memory).claims.values())), confidence=confidence)
    heard = retell(world, anna, bo, claim)
    assert heard is None or (heard.confidence <= confidence and heard.root == claim.root)


def test_what_is_told_can_be_asked_for_and_repeated(ada: Typist) -> None:
    assert "Cobb stole" in ada.type("ask anna about rumors")
    assert "Cobb stole" in ada.type("rumors")
    ada.type("north")
    assert "haven't done" in ada.type("tell cobb about 1")
    ada.type("south", "east")
    shift_regard(ada.simulation.world, npc(ada.simulation.world, "bo"), ada.entity, 60)
    ada.type("tell bo about 1")
    assert "Cobb stole" in ada.type("ask bo about cobb")


def test_a_player_can_lie_and_be_caught(ada: Typist) -> None:
    world = ada.simulation.world
    bo, anna = npc(world, "bo"), npc(world, "anna")
    ada.type("tell anna that cobb took")
    assert any(c.source == ada.id for c in anna.need(Memory).claims.values())
    assert regard(world, bo, ada.entity) == 0


def test_the_truth_is_not_talked_away_again(ada: Typist) -> None:
    world = ada.simulation.world
    anna, bo = npc(world, "anna"), npc(world, "bo")
    ada.type("buy blank", "east", "cast hands", "west", "show cast to anna")
    lie = Claim("rumor/quay.blamed", "common.stole", npc(world, "cobb").id, FLOUR, confidence=95)
    assert not believe(world, anna, replace(lie, root="rumor/quay.blamed", hops=2))
    truth = next(iter(anna.need(Memory).claims.values()))
    believe(world, bo, replace(lie, root="rumor/quay.blamed", hops=2, confidence=60))
    assert believe(world, bo, replace(truth, confidence=80, hops=2))
    assert [c.root for c in bo.need(Memory).claims.values()] == ["echo/quay.theft"]


def test_hearsay_fades_and_takes_its_ill_will_with_it(ada: Typist) -> None:
    world = ada.simulation.world
    bo, cobb = npc(world, "bo"), npc(world, "cobb")
    before = regard(world, bo, cobb)
    believe(
        world,
        bo,
        Claim("claim/x", "common.took", cobb.id, BREAD, "", 0, 40, "npc/quay.anna", 2, "claim/x"),
    )
    assert regard(world, bo, cobb) < before
    for day in range(12):
        fade(world, Hour(hour=4, day=day))
    assert "claim/x" not in bo.need(Memory).claims
    assert regard(world, bo, cobb) == before


def test_a_claim_with_no_place_does_not_mention_one(ada: Typist) -> None:
    world = ada.simulation.world
    claim = Claim("c", "common.took", npc(world, "bo").id, BREAD)
    assert tell(world, claim) == "Bo took a loaf"


# --- Trade ------------------------------------------------------------------------------------


def test_prices_climb_as_a_shelf_empties(ada: Typist) -> None:
    world = ada.simulation.world
    first = price(world, "quay.bakery", BREAD, ada.entity)
    said = ada.type("buy 3 loaves")
    assert "3 loaves" in said
    assert price(world, "quay.bakery", BREAD, ada.entity) > first
    assert len([i for i in world.items(ada.id) if i.proto == BREAD]) == 3


@given(st.integers(0, 40))
def test_a_shop_never_pays_more_than_it_charges(stock: int) -> None:
    world = Simulation(*quay()).world
    shelf(world, "quay.bakery")[BREAD] = stock
    assert offer(world, "quay.bakery", BREAD) <= price(world, "quay.bakery", BREAD)


def test_you_cannot_buy_what_you_cannot_afford(ada: Typist) -> None:
    pay(ada.entity, -purse(ada.entity))
    assert "you have 0" in ada.type("buy bread")
    assert "sell" not in ada.type("inventory")


def test_a_shop_is_shut_while_its_keeper_is_out(ada: Typist) -> None:
    ada.simulation.world.move(npc(ada.simulation.world, "anna"), "room/quay.hall")
    assert "isn't here" in ada.type("buy bread")


def test_bread_stops_when_the_flour_does_and_the_baker_says_why(ada: Typist) -> None:
    world = ada.simulation.world
    npc(world, "dell").vars["idle"] = True
    shelf(world, "quay.store")[FLOUR] = 0
    shelf(world, "quay.bakery").update({FLOUR: 0, BREAD: 0})
    ada.wait(30)
    said = ada.type("ask anna about bread")
    assert "none left" in said
    assert "no sack of flour" in said


def test_the_carter_moves_real_flour(ada: Typist) -> None:
    world = ada.simulation.world
    shelf(world, "quay.bakery")[FLOUR] = 0
    before = shelf(world, "quay.store")[FLOUR]
    ada.wait(75)
    assert shelf(world, "quay.store")[FLOUR] < before
    assert shelf(world, "quay.bakery")[FLOUR] + shelf(world, "quay.bakery")[BREAD] > 6


def test_carriers_do_not_bury_a_shop_in_goods(ada: Typist) -> None:
    world = ada.simulation.world
    shelf(world, "quay.store")[FLOUR] = 500
    for _ in range(5):
        npc(world, "dell").place = "room/quay.mill"
        haul(world)
        npc(world, "dell").place = "room/quay.square"
        haul(world)
    assert shelf(world, "quay.bakery")[FLOUR] <= 4


def test_a_shift_makes_goods_and_pays(ada: Typist) -> None:
    world = ada.simulation.world
    had, loaves = purse(ada.entity), shelf(world, "quay.bakery")[BREAD]
    assert "earn 4" in ada.type("work")
    assert purse(ada.entity) == had + 4
    assert shelf(world, "quay.bakery")[BREAD] == loaves + 3
    assert "rest" in ada.type("work")


# --- Compact ----------------------------------------------------------------------------------


def carry(player: Typist, clause: str) -> str:
    return player.type("north", f"propose {clause}") + player.wait(140)


def test_a_motion_is_seconded_by_interest_and_carried(ada: Typist) -> None:
    said = carry(ada, "fair price")
    assert "Cobb has seconded" in said
    assert "3 for, 1 against. Carried." in said
    assert measure(ada.simulation.world, "cap") == 120


def test_the_moot_bell_brings_somebody_who_agrees(ada: Typist) -> None:
    world = ada.simulation.world
    shift_regard(world, npc(world, "cobb"), ada.entity, -100)  # He won't, though he's there.
    assert "Bo has seconded" in carry(ada, "one loaf")


def test_nobody_seconds_what_nobody_wants(ada: Typist) -> None:
    npc(ada.simulation.world, "anna").need(Memory).claims.clear()  # Or she'd want a levy.
    assert "It falls" in carry(ada, "wall levy")
    assert measure(ada.simulation.world, "levy") is None


def test_a_cap_holds_prices_down(ada: Typist) -> None:
    world = ada.simulation.world
    shelf(world, "quay.bakery")[BREAD] = 0
    assert price(world, "quay.bakery", BREAD) == 20
    adopt(world, "quay.fair_price", 120, ada.id)
    assert price(world, "quay.bakery", BREAD) == 12


def test_a_levy_fills_the_works_fund(ada: Typist) -> None:
    world = ada.simulation.world
    adopt(world, "quay.wall_levy", 50, ada.id)
    ada.type("buy bread")
    assert world.state.vars[FUND] == 5


def test_a_ration_limits_each_day(ada: Typist) -> None:
    adopt(ada.simulation.world, "quay.one_loaf", 1, ada.id)
    said = ada.type("buy 2 loaves")
    assert "The ration is 1" in said
    ada.wait(60 * 24)
    assert "You buy a loaf" in ada.type("buy bread")


def test_a_breach_is_possible_and_talked_about(ada: Typist) -> None:
    world = ada.simulation.world
    adopt(world, "quay.finders", 0, ada.id)
    world.spawn("common.cork", "room/quay.flat")
    cobb = npc(world, "cobb")
    world.move(cobb, "room/quay.flat")
    ada.type("south")
    assert "breaks the compact" in ada.type("take cork")
    assert any(c.act == "common.flouted" for c in cobb.need(Memory).claims.values())


def test_a_bar_stops_people_until_it_is_repealed(ada: Typist) -> None:
    world = ada.simulation.world
    ada.type("north")
    adopt(world, "quay.closed_mill", 0, ada.id)
    ada.type("south")
    assert "closes the roads" in ada.type("east")
    world.part(Compact).laws.clear()
    ada.type("east")
    assert ada.place == "quay.mill"


def test_belief_moves_a_vote(ada: Typist) -> None:
    ada.type("ask anna about rumors")
    assert "second it" in ada.type("ask anna about the wall levy")
    ada.type("east")
    assert "dead body" in ada.type("ask bo about the wall levy")


def test_players_vote_and_only_one_motion_stands(ada: Typist) -> None:
    ben = join(ada.simulation, "Ben")
    ada.type("north", "propose wall levy")
    assert "one motion at a time" in ada.type("propose one loaf")
    ben.type("north")
    assert "can't second your own" in ada.type("second")
    ben.type("second")
    assert "counted" in ben.type("vote no")


def test_numbers_outside_the_range_are_refused(ada: Typist) -> None:
    assert "from 100 to 200" in ada.type("north", "propose fair price at 900")


def test_a_vote_counts_for_the_side_it_names(ada: Typist) -> None:
    ben = join(ada.simulation, "Ben")
    ada.type("north", "propose fair price")
    ben.type("north", "vote no")
    motion = ada.simulation.world.part(Compact).proposal
    assert motion
    assert motion.votes[ben.id] is False
    ben.type("vote yes")
    assert motion.votes[ben.id] is True


def test_a_breach_is_told_once_in_two_hours(ada: Typist) -> None:
    world = ada.simulation.world
    adopt(world, "quay.finders", 0, ada.id)
    for _ in range(3):
        world.spawn("common.cork", "room/quay.flat")
    ada.type("south")
    assert "breaks the compact" in ada.type("take cork")
    assert "breaks the compact" not in ada.type("take cork")
    told = world.part(Compact).breaches
    told.update({who: tick - 121 for who, tick in told.items()})
    assert "breaks the compact" in ada.type("take cork")
