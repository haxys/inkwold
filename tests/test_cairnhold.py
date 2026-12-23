"""Cairnhold's fighting: blows are seen coming, each has an answer, and losing costs nothing."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from engine.api import level, most, number, shift, task_of
from engine.inputs import Leave
from engine.simulation import Simulation
from games.cairnhold.afflictions import Ailing, Coated, poison
from games.cairnhold.shadow import hidden_from
from games.cairnhold.skills.definitions import Learned, Perk, Skill
from games.cairnhold.skills.growing import level_of, practise
from games.cairnhold.vitals.creatures import Blow
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.vitals.fights import Bested, Fight
from tests.cairn import (
    ANSWERS,
    armed,
    begin,
    cairnhold,
    coming,
    fought,
    health,
    learn,
    put,
    until_blow,
    wolf,
)
from tests.support import Typist, join


@pytest.fixture
def ada() -> Typist:
    return begin()


# --- The fight --------------------------------------------------------------------------------


def test_watching_it_beats_only_swinging() -> None:
    careful = [fought(armed(begin(seed)), lambda blow: ANSWERS[blow]) for seed in range(12)]
    careless = [fought(armed(begin(seed)), lambda blow: "") for seed in range(12)]
    bare = [fought(begin(seed), lambda blow: "") for seed in range(12)]
    assert all(won for won, _, _ in careful), careful
    assert min(left for _, _, left in careful) > 40, careful
    assert all(20 <= seconds <= 120 for _, seconds, _ in careful), careful
    mean = sum(left for _, _, left in careless) / 12
    assert mean < sum(left for _, _, left in careful) / 12 - 25, careless
    assert not any(won for won, _, _ in bare), bare


@pytest.mark.parametrize(("blow", "answer"), ANSWERS.items())
def test_each_blow_has_an_answer(ada: Typist, blow: str, answer: str) -> None:
    armed(ada).wait(6)
    put(ada, "pass.thicket")
    until_blow(ada, blow)
    before = health(ada)
    ada.type(answer)
    ada.wait(6)
    assert health(ada) > before - 6


def test_no_shield_stops_a_leap(ada: Typist) -> None:
    armed(ada).wait(6)
    put(ada, "pass.thicket")
    until_blow(ada, "pass.leap")
    before = health(ada)
    ada.type("block")
    assert "Dodge it" in ada.wait(6)
    assert health(ada) < before - 10


def test_walking_out_on_a_blow_lets_it_land(ada: Typist) -> None:
    ada.wait(6)
    put(ada, "pass.thicket")
    until_blow(ada, "pass.bite")
    before = health(ada)
    said = ada.type("west")
    assert "The grey wolf bites you for" in said
    assert health(ada) < before
    assert ada.entity.place == "room/pass.road"


def test_it_watches_before_it_attacks(ada: Typist) -> None:
    ada.wait(6)
    put(ada, "pass.thicket")
    assert "looks straight at you" in ada.wait(2)
    assert not coming(ada)
    ada.wait(12)
    assert coming(ada)


def test_scorch_spends_ember_and_ignores_armour(ada: Typist) -> None:
    ada.wait(6)
    put(ada, "pass.thicket")
    ada.type("scorch wolf")
    ada.wait(2)
    beast = wolf(ada)
    assert beast
    assert health(ada, beast) < 90
    assert level(ada.simulation.world, ada.entity, "ember") <= 80
    shift(ada.simulation.world, ada.entity, "ember", -100)
    assert "isn't enough" in ada.type("scorch wolf")


# --- Winning and losing -----------------------------------------------------------------------


def world_minutes(ada: Typist, minutes: int) -> int:
    return ada.simulation.world.ticks(minutes)


def test_losing_costs_the_walk_and_some_aching(ada: Typist) -> None:
    armed(ada).wait(6)
    put(ada, "pass.thicket")
    shift(ada.simulation.world, ada.entity, "health", -99)
    said = ada.wait(60)
    assert "Somebody found you" in said
    assert ada.entity.place == "room/hold.hearth"
    assert health(ada) >= 50
    assert len(ada.simulation.world.items(ada.id)) == 3
    assert most(ada.simulation.world, ada.entity, "health") == 85
    ada.wait(world_minutes(ada, 21))
    assert most(ada.simulation.world, ada.entity, "health") == 100


def test_everyone_who_helped_gets_a_share(ada: Typist) -> None:
    bo = join(ada.simulation, "Bo")
    ada.wait(6)
    for who in (ada, bo):
        put(who, "pass.thicket")
    beast = wolf(ada)
    assert beast
    ada.type("attack wolf")
    ada.wait(4)
    shift(ada.simulation.world, beast, "health", 5 - health(ada, beast))
    bo.type("scorch wolf")
    bo.wait(3)
    assert wolf(ada) is None
    for who in (ada, bo):
        assert [e.proto for e in ada.simulation.world.items(who.id)] == ["pass.pelt"]
        assert who.entity.need(Bested).kinds == {"pass.wolf": 1}


def test_the_wolf_comes_back_in_its_own_time(ada: Typist) -> None:
    ada.wait(6)
    beast = wolf(ada)
    assert beast
    ada.simulation.world.destroy(beast)
    ada.wait(60)
    assert wolf(ada) is None
    ada.wait(45)
    assert wolf(ada)


def test_a_fight_goes_on_across_a_restart(ada: Typist) -> None:
    armed(ada).wait(6)
    put(ada, "pass.thicket")
    ada.type("attack wolf")
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    again = Typist(Simulation.restore(*cairnhold(), saved), "Ada")
    again.wait(4)
    beast = wolf(again)
    assert beast
    assert health(again, beast) < 95


def test_someone_who_drops_out_is_left_alone(ada: Typist) -> None:
    ada.wait(6)
    put(ada, "pass.thicket")
    until_blow(ada, "pass.bite")
    before = health(ada)
    ada.simulation.apply(Leave(player=ada.id))
    ada.wait(60)
    assert health(ada) >= before
    assert not ada.entity.need(Fight).target


# --- Other people -----------------------------------------------------------------------------


@pytest.mark.parametrize("room", ["hold.gatehouse", "hold.yard", "pass.road"])
@pytest.mark.parametrize("how", ["attack bo", "shove bo", "scorch bo"])
def test_people_are_safe_from_each_other(ada: Typist, room: str, how: str) -> None:
    bo = join(ada.simulation, "Bo")
    put(ada, room)
    put(bo, room)
    assert "take it to the ring" in ada.type(how)
    ada.wait(8)
    assert health(bo) == 100


def test_the_ring_is_where_people_fight(ada: Typist) -> None:
    bo = join(ada.simulation, "Bo")
    armed(ada)
    for who in (ada, bo):
        put(who, "hold.ring")
    ada.type("attack bo")
    ada.wait(8)
    assert health(bo) < 100
    shift(ada.simulation.world, bo.entity, "health", -99)
    said = bo.wait(20)
    assert "lost nothing but the bout" in said
    assert bo.entity.place == "room/hold.yard"
    assert health(bo) == 100


def test_the_ring_teaches_nothing_and_a_shove_breaks_a_guard(ada: Typist) -> None:
    bo = join(ada.simulation, "Bo")
    armed(ada)
    for who in (ada, bo):
        put(who, "hold.ring")
    before = dict(ada.entity.need(Learned).practice)
    ada.type("attack bo")
    ada.wait(8)
    assert health(bo) < 100
    assert ada.entity.need(Learned).practice == before
    ada.type("stop")
    bo.type("attack ada")
    ada.type("block")
    assert "Ada staggers" in bo.type("shove") + bo.wait(3), "whoever is hitting you can be named so"
    assert ada.entity.need(Fight).guard == ""


def test_a_fight_is_over_when_nothing_is_left_in_it(ada: Typist) -> None:
    armed(ada).wait(6)
    put(ada, "pass.thicket")
    world = ada.simulation.world
    wolf = next(e for e in world.of_kind("npc") if e.proto == "pass.wolf")
    ada.type("attack wolf")
    ada.wait(4)
    hurt(world, wolf, 999, ada.entity)
    assert "trying to kill you" not in ada.type("rest")


def test_a_perk_that_suits_nobody_makes_a_gauge_longer(ada: Typist) -> None:
    world, learned = ada.simulation.world, ada.entity.need(Learned)
    learned.points = 1
    before = most(world, ada.entity, "stamina")
    ada.type("grow stamina")
    assert most(world, ada.entity, "stamina") == before + 10
    assert learned.points == 0
    assert "next level" in ada.type("grow stamina")


def test_mending_what_has_healed_costs_nothing(ada: Typist) -> None:
    world = ada.simulation.world
    shift(world, ada.entity, "health", -5)
    ada.type("mend")
    shift(world, ada.entity, "health", 5)
    assert "keep your Ember" in ada.wait(5)
    assert level(world, ada.entity, "ember") == 100


def test_nobody_quarrels_with_the_sergeant(ada: Typist) -> None:
    assert "no quarrel" in ada.type("attack ide")


# --- The first quest --------------------------------------------------------------------------


def test_the_first_quest_can_be_finished(ada: Typist) -> None:
    ada.type("talk to ide", "1", "1", "2")
    assert "Scratches" in ada.type("journal")
    armed(ada)
    assert "You are armed" in ada.type("journal")
    ada.type("east", "eat stew")
    assert number(ada.simulation.world, ada.entity, "health", 100) == 120
    won, _, _ = fought(ada, lambda blow: ANSWERS[blow])
    assert won
    ada.type("west", "south", "talk to ide", "1")
    assert "a quiet night" in ada.type("journal")
    ada.type("wear tooth")
    assert level(ada.simulation.world, ada.entity, "ember") > 0


# --- Skills and perks -------------------------------------------------------------------------


def test_skills_grow_with_what_is_done(ada: Typist) -> None:
    fought(armed(ada), lambda blow: ANSWERS[blow])
    skills = ada.entity.need(Learned).skills
    assert min(skills["ways.arms"], skills["ways.guard"]) > 10
    assert "ways.flame" not in skills
    assert "Arms 1" in ada.type("skills")


def test_a_level_gives_a_perk_and_a_longer_gauge(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    assert "next level" in ada.type("grow health")
    practise(world, who, "ways.arms", 70)
    learned = who.need(Learned)
    assert learned.points == 1
    assert level_of(who) == 2
    before = most(world, who, "health")
    assert "can now reach" in ada.type("grow health")
    assert most(world, who, "health") == before + 10
    assert "Choose it" in ada.type("skills arms")
    assert "You have learned Firm Grip" in ada.type("learn firm grip")
    assert number(world, who, "power") == 2
    assert "You know it" in ada.type("learn firm grip")
    assert "needs Guard 15" in ada.type("learn braced")
    assert "comes after Firm Grip" not in ada.type("learn follow through")


def test_perks_come_in_order(ada: Typist) -> None:
    ada.entity.need(Learned).points = 3
    ada.entity.need(Learned).skills["ways.arms"] = 60
    assert "comes after Wide Arc" in ada.type("learn the last word")


def test_what_was_learned_is_kept(ada: Typist) -> None:
    learn(ada, "firm_grip", "braced")
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    again = Simulation.restore(*cairnhold(), saved)
    kept = again.world.entities[ada.id].need(Learned)
    assert kept == ada.entity.need(Learned)


def test_every_perk_changes_something() -> None:
    """A perk that lends a number nobody reads would be a lie. Each number is read in the code."""
    game, content = cairnhold()
    code = "".join(p.read_text("utf-8") for p in Path("games/cairnhold").rglob("*.py"))
    for ref, perk in content.all(Perk).items():
        for name in perk.lends:
            read = f'"{name}"' in code or name in game.gauges or name == "capacity"
            read = read or (name.endswith("_ease") and 'f"{what}_ease"' in code)
            assert read, f"{ref} lends {name}, which nothing asks about"


def test_every_skill_has_seven_perks() -> None:
    _, content = cairnhold()
    count = Counter(perk.skill for perk in content.all(Perk).values())
    assert set(count) == set(content.all(Skill))
    assert set(count.values()) == {7}


# --- What perks do ----------------------------------------------------------------------------


def test_the_answer_strikes_back(ada: Typist) -> None:
    learn(armed(ada), "braced", "settled_shield", "answer")
    put(ada, "pass.thicket")
    until_blow(ada, "pass.bite")
    before = health(ada, wolf(ada))
    ada.type("block")
    assert "catch the grey wolf with the edge" in ada.wait(6)
    assert health(ada, wolf(ada)) < before


def test_someone_can_refuse_to_fall(ada: Typist) -> None:
    world = ada.simulation.world
    learn(ada, "steady_light", "shell", "shared_warmth", "last_ember")
    beast = world.spawn_npc("pass.wolf", ada.entity.place or "")
    hurt(world, ada.entity, 500, beast)
    assert health(ada) == 30
    assert not ada.entity.has(Bested)


# --- Spells -----------------------------------------------------------------------------------


def test_spells_must_be_learned(ada: Typist) -> None:
    assert "don't know how to flare" in ada.type("cast flare at ide")
    assert "Flare" in ada.type("spells")
    learn(ada, "kindled", "flare")
    ada.wait(6)
    put(ada, "pass.thicket")
    ada.type("cast flare")
    beast = wolf(ada)
    before = health(ada, beast)
    ada.wait(4)
    assert health(ada, beast) < before - 10


def test_mending_gives_health_for_ember_and_clears_venom(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    shift(world, who, "health", -60)
    poison(world, who, who, 3, 30)
    before, ember = health(ada), level(world, who, "ember")
    ada.type("mend")
    ada.wait(3)
    assert health(ada) > before + 15
    assert level(world, who, "ember") < ember
    assert not who.has(Ailing)


def test_snap_stops_what_no_shove_would(ada: Typist) -> None:
    learn(armed(ada), "kindled", "cold_snap")
    put(ada, "pass.thicket")
    until_blow(ada, "pass.leap")
    before = health(ada)
    ada.type("cast snap")
    ada.wait(6)
    assert health(ada) >= before


def test_hush_ends_a_fight(ada: Typist) -> None:
    learn(ada, "steady_light", "hush")
    put(ada, "pass.thicket")
    until_blow(ada, "pass.bite")
    ada.type("cast hush")
    ada.wait(3)
    before = health(ada)
    ada.wait(25)
    assert wolf(ada)
    assert not coming(ada)
    assert health(ada) >= before


def test_a_spell_costs_nothing_if_it_is_broken_off(ada: Typist) -> None:
    world, who = ada.simulation.world, ada.entity
    ember = level(world, who, "ember")
    assert "aren't hurt" in ada.type("mend")
    shift(world, who, "health", -10)
    ada.type("mend", "stop")
    ada.wait(4)
    assert level(world, who, "ember") >= ember


# --- Going unseen -----------------------------------------------------------------------------


def seconds_unseen(ada: Typist) -> int:
    ada.wait(6)
    ada.type("sneak")
    put(ada, "pass.thicket")
    for second in range(120):
        ada.wait(1)
        beast = wolf(ada)
        if beast and not hidden_from(ada.entity, beast):
            return second
    return 120


def test_better_shadow_stays_unseen_longer() -> None:
    clumsy = [seconds_unseen(begin(seed)) for seed in range(12)]
    good = []
    for seed in range(12):
        ada = begin(seed)
        ada.entity.need(Learned).skills["ways.shadow"] = 100
        good.append(seconds_unseen(ada))
    assert sum(good) > 3 * sum(clumsy), (clumsy, good)


def from_hiding(seed: int) -> bool:
    ada = armed(begin(seed))
    ada.entity.need(Learned).skills["ways.shadow"] = 100
    learn(ada, "soft_step", "from_the_dark", "unseen_hand")
    ada.wait(6)
    ada.type("sneak")
    put(ada, "pass.thicket")
    beast = wolf(ada)
    before = health(ada, beast)
    if "take the grey wolf unawares" not in ada.type("attack") + ada.wait(4):
        return False
    assert health(ada, beast) < before - 30
    assert "keep low" not in ada.type("attack")
    return True


def test_a_blow_from_hiding_is_much_harder() -> None:
    """Even the best are noticed now and then, so this asks for most of the time."""
    assert sum(from_hiding(seed) for seed in range(8)) >= 6


def test_nobody_hides_in_plain_sight_without_learning_to(ada: Typist) -> None:
    armed(ada)
    put(ada, "pass.thicket")
    until_blow(ada, "pass.bite")
    assert "looking straight at you" in ada.type("sneak")
    learn(ada, "soft_step", "half_turn", "gone")
    ada.type("sneak")
    assert not coming(ada)


# --- Venom ------------------------------------------------------------------------------------


def test_a_coated_blade_goes_on_hurting(ada: Typist) -> None:
    armed(ada).wait(6)
    world = ada.simulation.world
    sword = next(e for e in world.items(ada.id) if e.proto == "hold.sword")
    sword.put(Coated(harm=3, seconds=10, doses=1))
    assert "venom on it" in ada.type("look at sword")
    put(ada, "pass.thicket")
    ada.type("attack")
    for _ in range(30):
        ada.wait(1)
        if not sword.has(Coated):
            break
    beast = wolf(ada)
    assert beast
    assert beast.has(Ailing)
    ada.type("stop")
    before = health(ada, beast)
    ada.wait(5)
    assert health(ada, beast) <= before - 10


def test_a_blow_gives_six_seconds_and_tab_knows_what_matters(ada: Typist) -> None:
    world, parser = ada.simulation.world, ada.simulation.game.parser
    assert {blow.ready for blow in world.content.all(Blow).values()} == {6}
    ada.wait(6)
    put(ada, "pass.thicket")
    assert parser.complete(world, ada.entity, "b") != ["block"]
    ada.type("attack wolf")
    until_blow(ada, "pass.bite")
    typed = {letter: parser.complete(world, ada.entity, letter) for letter in "bds"}
    assert typed == {"b": ["block"], "d": ["dodge"], "s": ["shove"]}
    assert "attack " in parser.complete(world, ada.entity, "att"), "the rest still works"


def test_creatures_take_turns_so_that_each_blow_can_be_answered(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(6)
    put(ada, "mine.glow")
    ada.wait(2)
    ada.type("attack")
    busy = 0
    for _ in range(200):
        ada.wait(1)
        shift(world, ada.entity, "health", 200)
        near = world.characters("room/mine.glow")
        tasks = [task_of(world, e) for e in near if e.kind == "npc"]
        coming = [t for t in tasks if t and t.name == "blow"]
        assert len(coming) <= 1
        busy += len(coming)
    assert busy > 20


def test_a_guard_keeps_venom_out(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(6)
    put(ada, "fen.pool")
    ada.wait(2)
    ada.type("attack")
    for _ in range(400):
        ada.wait(1)
        shift(world, ada.entity, "health", 200)
        tasks = [task_of(world, e) for e in world.characters("room/fen.pool")]
        if any(t and t.data.get("blow") == "fen.strike" for t in tasks):
            break
    ada.entity.parts.pop(Ailing, None)
    said = ada.type("block") + ada.wait(7)
    assert "on a raised guard" in said
    assert "into your blood" not in said


def test_asking_for_more_time_gives_more_warning(ada: Typist) -> None:
    world = ada.simulation.world
    ada.wait(6)
    ada.type("more time")
    put(ada, "fen.pool")
    ada.type("attack")
    warned = 0
    for _ in range(200):
        ada.wait(1)
        shift(world, ada.entity, "health", 200)
        tasks = [t for e in world.characters("room/fen.pool") if (t := task_of(world, e))]
        warned = max([warned, *(t.ends - world.tick for t in tasks if t.name == "blow")])
    assert warned >= 9
    assert "six seconds" in ada.type("usual time")


def test_what_people_naturally_type_is_understood(ada: Typist) -> None:
    ada.wait(6)
    assert "Gatehouse" in ada.type("look around")
    assert "number" not in ada.type("make crab cap")
    assert "Tab" in ada.type("help keys")
    assert "Tab" in ada.type("help screen reader")
