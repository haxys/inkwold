"""Cairnhold's makers: gathering, forging, binding, brewing, and living by the sale of it."""

from __future__ import annotations

import json
import re

import pytest

from engine.api import Entity, Item, Room, level, number, shift, worth_of
from engine.simulation import Simulation
from games.cairnhold.binding import Boons
from games.cairnhold.brewing.bottles import Brewed
from games.cairnhold.brewing.definitions import Ingredient, Tasted, Trait
from games.cairnhold.gathering import Source
from games.cairnhold.making import STATIONS, Recipe
from games.cairnhold.purse import Purse, pay, silver_of
from games.cairnhold.skills.definitions import Learned, skill_of
from games.cairnhold.trade.consigning import room_on_shelf
from games.cairnhold.trade.definitions import Market, OnSale, Shop
from games.cairnhold.trade.prices import asking, offering
from games.cairnhold.trade.town import restock
from games.cairnhold.wrought import Boon, Made, refresh
from tests.cairn import begin, cairnhold, learn, put
from tests.support import Typist, join


@pytest.fixture
def ada() -> Typist:
    return begin()


def world_day(ada: Typist) -> int:
    return ada.simulation.world.ticks(24 * 60)


def give(ada: Typist, *kinds: str) -> list[Entity]:
    """Put things in someone's hands, by their short names."""
    world = ada.simulation.world
    named = [k if "." in k else f"craft.{k}" for k in kinds]
    return [world.spawn(kind, ada.id) for kind in named]


def has(ada: Typist, kind: str) -> list[Entity]:
    return [i for i in ada.simulation.world.items(ada.id) if i.proto == f"craft.{kind}"]


def skilled(ada: Typist, skill: str, level: int) -> None:
    ada.entity.need(Learned).skills[f"craft.{skill}"] = level


# --- Gathering --------------------------------------------------------------------------------


def test_ore_is_mined_until_it_runs_out_and_comes_back(ada: Typist) -> None:
    put(ada, "pass.scree")
    assert "seam of iron ore" in ada.type("look")
    ada.type("mine iron")
    ada.wait(40)
    assert len(has(ada, "iron_ore")) == 8
    assert "Give it time" in ada.type("mine iron")
    ada.wait(45)
    ada.type("mine iron")
    ada.wait(10)
    assert len(has(ada, "iron_ore")) in (9, 10)


def test_nobody_takes_anybody_elses(ada: Typist) -> None:
    bea = join(ada.simulation, "Bea")
    for one in (ada, bea):
        put(one, "pass.scree")
        one.type("gather iron")
    ada.wait(40)
    assert len(has(ada, "iron_ore")) == len(has(bea, "iron_ore")) == 8


def test_gathering_stops_when_someone_can_carry_no_more(ada: Typist) -> None:
    give(ada, *["plate"] * 2, "steel_sword", "steel_sword", "steel_sword")
    put(ada, "pass.scree")
    ada.type("mine iron")
    assert "can't carry any more" in ada.wait(20)


# --- Making -----------------------------------------------------------------------------------


def test_ore_becomes_a_bar_and_a_bar_a_knife(ada: Typist) -> None:
    give(ada, "iron_ore", "iron_ore", "leather")
    assert "need a forge" in ada.type("make iron bar")
    put(ada, "hold.smithy")
    ada.type("make iron bar")
    ada.wait(5)
    assert has(ada, "iron_bar")
    assert not has(ada, "iron_ore")
    ada.type("make knife")
    ada.wait(6)
    knife = has(ada, "knife")[0]
    assert "Ada made it" in ada.type("look at knife")
    assert knife.need(Made).maker == "Ada"


def test_several_can_be_made_at_once(ada: Typist) -> None:
    give(ada, *["iron_ore"] * 7)
    put(ada, "hold.smithy")
    ada.type("make 5 iron bars")
    ada.wait(20)
    assert (len(has(ada, "iron_bar")), len(has(ada, "iron_ore"))) == (3, 1)


def test_making_needs_skill_perks_and_materials(ada: Typist) -> None:
    put(ada, "hold.smithy")
    assert "takes Smithing 12" in ada.type("make iron sword")
    assert "still need 2 lumps of iron ore" in ada.type("make iron bar")
    skilled(ada, "smithing", 60)
    assert "takes Steelwork" in ada.type("make steel sword")
    learn(ada, "craft.steady_hammer", "craft.steelwork")
    assert "still need 2 steel bars" in ada.type("make steel sword")


def made(skill: int, count: int = 12) -> list[int]:
    grades = []
    for seed in range(count):
        ada = begin(seed)
        skilled(ada, "smithing", skill)
        give(ada, "iron_bar", "iron_bar", "leather")
        put(ada, "hold.smithy")
        ada.type("make iron sword")
        ada.wait(8)
        grades.append(has(ada, "iron_sword")[0].need(Made).grade)
    return grades


def test_better_smiths_make_better_things() -> None:
    new, good, best = made(12), made(30), made(70)
    assert sum(new) < sum(good) < sum(best)
    assert min(best) == 4


def test_gathered_forged_honed_and_bound_beats_the_shop_and_lasts(ada: Typist) -> None:
    """From the ground to the hand: the whole life of a sword."""
    world = ada.simulation.world
    skilled(ada, "smithing", 28)  # Enough for a fine one, whatever the luck.
    skilled(ada, "binding", 24)
    put(ada, "pass.scree")
    ada.type("mine iron")
    ada.wait(30)
    give(ada, "leather", "drovers_axe", "shard")
    put(ada, "hold.smithy")
    ada.type("make 3 iron bars")
    ada.wait(12)
    ada.type("make iron sword")
    ada.wait(6)
    assert "honed" not in ada.type("look at sword")
    ada.type("hone sword")
    assert "as good as it will get" in ada.type("hone sword")
    put(ada, "hold.tower")
    assert "yet to learn how" in ada.type("bind weight into sword")
    assert "You can bind things of weight" in ada.type("unmake axe")
    assert not has(ada, "drovers_axe")
    assert "It takes" in ada.type("bind weight into sword")
    assert "has that in it already" in ada.type("bind weight into sword")
    ada.type("hold sword")
    shops = world.content.need(Item, "craft.iron_sword").lends["power"]
    power = number(world, ada.entity, "power")
    assert power > shops * 1.4
    saved = json.loads(json.dumps(world.snapshot()))
    again = Typist(Simulation.restore(*cairnhold(), saved), "Ada")
    assert number(again.simulation.world, again.entity, "power") == power
    assert "of weight" in again.simulation.world.name(has(again, "iron_sword")[0])


# --- Binding ----------------------------------------------------------------------------------


def test_a_boon_goes_only_where_it_fits_and_only_once(ada: Typist) -> None:
    ada.entity.need(Boons).known += ["craft.cinders", "craft.weight"]
    give(ada, "iron_sword", "cap", "chip", "shard", "heart")
    put(ada, "hold.tower")
    assert "goes into things for the main hand" in ada.type("bind cinders into cap")
    assert "of cinders" in ada.type("bind cinders into sword with chip")
    assert not has(ada, "chip")
    assert "no room for more" in ada.type("bind weight into sword")
    learn(ada, "craft.fine_thread", "craft.deep_binding", "craft.twice_bound")
    assert "of cinders and weight" in ada.type("bind weight into sword")
    assert not has(ada, "heart")


def test_more_skill_binds_more_strongly(ada: Typist) -> None:
    world = ada.simulation.world
    ada.entity.need(Boons).known.append("craft.warding")
    put(ada, "hold.tower")
    lent = []
    for skill in (10, 60):
        skilled(ada, "binding", skill)
        cap, _ = give(ada, "cap", "shard")
        ada.type("bind warding into cap")
        ada.type("wear cap")
        lent.append(number(world, ada.entity, "armour"))
        world.destroy(cap)
    assert lent[1] > lent[0] + 2


# --- Brewing ----------------------------------------------------------------------------------


def test_tasting_finds_out_and_brewing_uses_it(ada: Typist) -> None:
    world = ada.simulation.world
    give(ada, "frostwort", "frostwort", "hearthmoss")
    assert "You taste mending" in ada.type("taste frostwort")
    assert "mending" in ada.type("plants")
    assert "need a still" in ada.type("brew frostwort with hearthmoss")
    put(ada, "hold.stillroom")
    ada.type("brew frostwort with hearthmoss")
    potion = has(ada, "potion")[0]
    assert world.name(potion) == "potion of mending"
    assert "craft.mending" in ada.entity.need(Tasted).known["craft.hearthmoss"]
    shift(world, ada.entity, "health", -60)
    before = level(world, ada.entity, "health")
    assert "gives back" in ada.type("drink potion")
    assert level(world, ada.entity, "health") > before + 15


def test_plants_with_nothing_in_common_make_mud(ada: Typist) -> None:
    give(ada, "hearthmoss", "wolfs_tongue")
    put(ada, "hold.stillroom")
    assert "mud" in ada.type("brew hearthmoss with wolf's tongue")
    assert not ada.simulation.world.items(ada.id)


def test_a_third_that_agrees_makes_it_stronger(ada: Typist) -> None:
    put(ada, "hold.stillroom")
    give(ada, "frostwort", "hearthmoss", "frostwort", "hearthmoss", "bog_cotton")
    ada.type("brew frostwort with hearthmoss", "brew frostwort with hearthmoss and bog cotton")
    two, three = (b.need(Brewed).traits["craft.mending"] for b in has(ada, "potion"))
    assert three > two


def test_a_venom_goes_on_a_blade_and_not_down_a_throat(ada: Typist) -> None:
    put(ada, "hold.stillroom")
    give(ada, "redcap", "venom_sac", "iron_sword", "cap")
    ada.type("brew redcap with venom sac")
    assert has(ada, "venom")
    assert "know better" in ada.type("drink venom")
    assert "no edge" in ada.type("coat cap with venom")
    assert "Enough for" in ada.type("coat sword with venom")


def test_everything_can_be_brewed_from_something() -> None:
    _, content = cairnhold()
    found = [t for i in content.all(Ingredient).values() for t in i.traits]
    for ref in content.all(Trait):
        assert found.count(ref) >= 2, ref


# --- Buying and selling -----------------------------------------------------------------------


def test_buying_costs_silver_and_selling_earns_it(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(40)
    put(ada, "hold.smithy")
    assert "Bera's rack" in ada.type("wares")
    assert "short" in ada.type("buy iron sword")
    pay(ada.entity, 90)
    ada.type("buy sword")
    assert has(ada, "iron_sword")
    left = silver_of(ada.entity)
    assert left == 100 - asking(world, ada.entity, 36)
    ada.type("sell sword")
    assert silver_of(ada.entity) == left + offering(world, ada.entity, 36)
    assert silver_of(ada.entity) < 100


def test_a_shop_tires_of_the_same_thing(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(40)
    put(ada, "hold.square")
    give(ada, *["knife"] * 12)
    first = silver_of(ada.entity)
    ada.type("sell knife")
    one = silver_of(ada.entity) - first
    ada.type("sell all knives")
    rest = silver_of(ada.entity) - first - one
    assert one * 11 * 0.5 <= rest < one * 11
    for _ in range(3):
        restock(world)
    after = silver_of(ada.entity)
    give(ada, "knife")
    ada.type("sell knife")
    assert silver_of(ada.entity) - after >= one - 1, "and wants it again later"


def test_what_is_gone_is_said_to_be(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(40)
    put(ada, "hold.square")
    world.part(Market).stock["hold.square"]["craft.leather"] = 0
    assert "when the next cart is in" in ada.type("buy strip of leather")


def test_things_with_one_name_are_told_apart_by_maker_and_price(ada: Typist) -> None:
    ada.wait(40)
    bea = join(ada.simulation, "Bea")
    for one in (ada, bea):
        put(one, "hold.square")
    for each in give(ada, "helm", "helm"):
        each.put(Made(maker="Ada"))
        refresh(ada.simulation.world, each)
    ada.type("leave helm for 50", "leave helm for 60")
    said = bea.type("buy steel helm")
    assert "by Ada for 50" in said
    assert "by Ada for 60" in said


def test_better_traders_get_more_of_the_shelf(ada: Typist) -> None:
    before = room_on_shelf(ada.entity)
    skilled(ada, "trade", 30)
    assert room_on_shelf(ada.entity) == before + 4


def test_boons_promises_what_the_shard_in_hand_would_do(ada: Typist) -> None:
    put(ada, "hold.tower")
    ada.entity.need(Boons).known.append("craft.wind")
    give(ada, "chip", "chain")
    told = re.search(r"lends you ([\d.]+) Stamina", ada.type("boons"))
    done = re.search(r"lends you ([\d.]+) Stamina", ada.type("bind wind into chain"))
    assert told
    assert done
    assert told[1] == done[1]


def test_silver_can_be_given(ada: Typist) -> None:
    bea = join(ada.simulation, "Bea")
    before = silver_of(bea.entity)
    ada.type("give 4 silver to bea", "pay bea 2")
    assert silver_of(bea.entity) == before + 6
    assert silver_of(ada.entity) == 4
    assert "You have 4 silver" in ada.type("give 40 silver to bea")


def test_a_shop_runs_out_of_silver_until_the_next_cart(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(40)
    put(ada, "hold.smithy")
    give(ada, *["steel_sword"] * 8)
    assert "no silver left for the rest" in ada.type("sell all steel swords")
    assert len(has(ada, "steel_sword")) == 3
    assert "more silver when the next cart is in" in ada.type("sell steel sword")
    world.turn_clock(10 * 60 + 58)
    ada.wait(world.ticks(3))
    assert world.part(Market).silver["hold.smithy"] >= 200


def test_a_shopkeeper_can_be_woken_because_nights_are_long(ada: Typist) -> None:
    ada.simulation.world.turn_clock(23 * 60)
    ada.wait(30)
    put(ada, "hold.smithy")
    said = ada.type("wares")
    assert "Bera Aske opens one eye" in said
    assert "1 short" in ada.type("buy iron bar"), "she would sell to anyone who could pay"
    ada.simulation.world.turn_clock(12 * 60)
    ada.wait(30)
    put(ada, "hold.smithy")
    assert "one eye" not in ada.type("wares")


def test_shops_never_buy_for_more_than_they_sell() -> None:
    ada = begin()
    world = ada.simulation.world
    ada.entity.need(Learned).perks += ["craft.good_company", "craft.long_purse"]
    skilled(ada, "trade", 100)
    for worth in range(1, 400):
        assert offering(world, ada.entity, worth) < asking(world, ada.entity, worth)


def test_what_one_player_leaves_another_can_buy(ada: Typist) -> None:
    ada.wait(40)
    bea = join(ada.simulation, "Bea")
    pay(bea.entity, 100)
    for one in (ada, bea):
        put(one, "hold.square")
    skilled(ada, "smithing", 40)
    give(ada, "cap")[0].name = "cap of testing"
    assert "to be sold for 20" in ada.type("leave cap for 20")
    assert not has(ada, "cap")
    assert "cap of testing" in bea.type("wares").lower()
    bea.type("buy cap of testing")
    assert has(bea, "cap")
    assert "Bea bought your cap of testing" in ada.wait(3)
    assert silver_of(ada.entity) == 10 + 18


def test_townsfolk_buy_what_is_fairly_priced_even_while_the_maker_is_away(ada: Typist) -> None:
    ada.wait(40)
    put(ada, "hold.square")
    fair, greedy = give(ada, "knife", "cap")
    ada.type("leave knife for 20", "leave cap for 100")
    ada.simulation.world.set_online(ada.entity, False)
    ada.wait(world_day(ada) * 2)
    world = ada.simulation.world
    assert world.get(fair.id) is None
    assert world.get(greedy.id)
    assert silver_of(ada.entity) == 28
    assert ada.entity.need(Purse).news
    world.set_online(ada.entity, True)
    assert "bought your iron knife" in ada.wait(3)
    ada.simulation.world.turn_clock(12 * 60)
    ada.wait(30)
    put(ada, "hold.square")
    assert "take back" in ada.type("buy iron cap")
    assert not has(ada, "cap")[0].has(OnSale)


def test_a_smith_can_live_by_it(ada: Typist) -> None:
    """Someone who never fights gathers, forges and sells for three days, and gets better at it."""
    world = ada.simulation.world
    start_skill = skill_of(ada.entity, "craft.smithing")
    for _ in range(3):
        ada.wait(world.ticks((8 * 60 + 40 - world.minute_of_day) % 1440 or 1))
        put(ada, "pass.scree")
        ada.type("mine iron")
        ada.wait(40)
        put(ada, "hold.smithy")
        ada.type("make 4 iron bars")
        ada.wait(20)
        if silver_of(ada.entity) < 32:
            ada.type("sell iron bar", "sell iron bar")
        ada.type(*["buy leather"] * 4, "make 4 knives")
        ada.wait(20)
        put(ada, "hold.square")
        for knife in has(ada, "knife"):
            ada.type(f"leave #{knife.id} for {worth_of(world, knife)}")
    ada.wait(world_day(ada))
    assert silver_of(ada.entity) > 40
    assert skill_of(ada.entity, "craft.smithing") >= start_skill + 4
    assert skill_of(ada.entity, "craft.trade") > 10
    assert skill_of(ada.entity, "ways.arms") == 10


# --- That it all hangs together ---------------------------------------------------------------


def test_everything_to_make_can_be_made_from_things_that_can_be_had() -> None:
    _, content = cairnhold()
    had = {s.item for s in content.all(Source).values()}
    had |= {i for s in content.all(Shop).values() for i in s.sells} | {"pass.pelt"}
    recipes = list(content.all(Recipe).values())
    for _ in recipes:
        had |= {r.makes for r in recipes if set(r.needs) <= had}
    missing = {n for r in recipes for n in r.needs if n not in had}
    assert missing <= {"craft.star_ore", "craft.star_bar", "craft.silver_ore"}, missing
    rooms = [tag for room in content.all(Room).values() for tag in room.tags]
    assert {r.station for r in recipes} <= set(STATIONS) & set(rooms)


def test_making_is_worth_more_than_what_it_uses() -> None:
    _, content = cairnhold()
    for ref, recipe in content.all(Recipe).items():
        cost = sum(content.need(Item, need).worth * n for need, n in recipe.needs.items())
        gain = content.need(Item, recipe.makes).worth * recipe.count
        assert gain > cost, f"{ref} is worth {gain} and takes {cost}"


def test_every_boon_is_on_something_and_fits_it() -> None:
    _, content = cairnhold()
    for ref, boon in content.all(Boon).items():
        assert boon.found_on, ref
        for item in boon.found_on:
            assert set(content.need(Item, item).wear) & set(boon.into), ref


def test_worth_follows_the_work(ada: Typist) -> None:
    world = ada.simulation.world
    skilled(ada, "smithing", 80)
    give(ada, "iron_bar", "iron_bar", "leather")
    put(ada, "hold.smithy")
    ada.type("make iron sword")
    ada.wait(8)
    assert worth_of(world, has(ada, "iron_sword")[0]) > 70
