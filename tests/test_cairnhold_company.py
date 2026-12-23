"""Several people in Cairnhold: fighting, selling and living side by side."""

from __future__ import annotations

from itertools import pairwise

from engine.api import Item, Journal, group_of, number, relocate
from engine.inputs import Leave
from engine.play.groups.project import Project
from engine.play.groups.works import advance
from engine.play.quests import begin
from engine.simulation import Simulation
from games.cairnhold.purse import pay, silver_of
from games.cairnhold.vitals.falling import hurt
from tests.cairn import cairnhold, health, wolf
from tests.fair_game import at_once, news
from tests.support import Typist
from tests.test_farewell import forget, traces
from tests.test_mail import held


def heroes(*names: str) -> list[Typist]:
    """These players, in one party, in the gatehouse."""
    everyone = at_once(Simulation(*cairnhold(), seed=1), *names)
    for other in everyone[1:]:
        everyone[0].type(f"party invite {other.name}")
        other.type("party join")
    return everyone


def go(room: str, *who: Typist) -> None:
    for each in who:
        world = each.simulation.world
        place = world.room(room)
        assert place
        relocate(world, each.entity, place)
        world.settle()
        each.lines.clear()


def stage(who: Typist, quest: str) -> str:
    state = who.entity.need(Journal).quests.get(quest)
    return state.stage if state else ""


def test_a_party_shares_what_it_brings_down() -> None:
    ada, bram, cy = heroes("Ada", "Bram", "Cy")
    for one in (ada, bram):
        one.type("talk to ide")
    cy.type("party leave")
    ada.wait(6)
    go("pass.thicket", ada, bram, cy)
    beast, world = wolf(ada), ada.simulation.world
    assert beast
    hurt(world, beast, 999, ada.entity)
    world.settle()

    def bested(who: Typist) -> bool:
        (rule,) = world.game.rules.parse_conditions({"bested": "pass.wolf"})
        return rule.test(world.context(who.entity))

    assert [bested(one) for one in (ada, bram, cy)] == [True, True, False]


def test_a_party_takes_the_ring_back_together() -> None:
    ada, bram = heroes("Ada", "Bram")
    world = ada.simulation.world
    for one in (ada, bram):
        begin(world, one.entity, "fen.ring")
    go("fen.chamber", ada, bram)
    world.spawn("fen.ring", ada.id)
    ada.wait(5)
    assert (stage(ada, "fen.ring"), stage(bram, "fen.ring")) == ("return", "return")
    ada.type("put ring back")
    ada.wait(5)
    assert (stage(ada, "fen.ring"), stage(bram, "fen.ring")) == ("tell", "tell")
    go("fen.stilts", ada, bram)
    before = silver_of(bram.entity)
    ada.entity.vars["told_teal"] = True
    ada.wait(5)
    assert (stage(ada, "fen.ring"), stage(bram, "fen.ring")) == ("quiet", "quiet")
    assert silver_of(bram.entity) == before + 50


def shopkeeping() -> tuple[Typist, Typist]:
    """Ada, who has a stall, and Bram, with money."""
    ada, bram = heroes("Ada", "Bram")
    for one in (ada, bram):
        one.type("take sword")
        pay(one.entity, 100)
        one.wait(3)
    go("hold.row", ada, bram)
    assert "You have no stall here" in ada.type("leave sword for 30")
    assert "is yours for 30 days" in ada.type("home take red stall")
    return ada, bram


def test_a_stall_sells_to_other_players() -> None:
    ada, bram = shopkeeping()
    assert "You ask 30 silver" in ada.type("leave sword for 30")
    assert "You ask 25 silver" in ada.type("leave sword for 25")
    assert "Plain sword: Weapon 9. Buy for 25" in bram.type("wares")
    assert "That is Ada's" in bram.type("take sword from red stall")
    ada.simulation.apply(Leave(player=ada.id))
    mine, theirs = silver_of(ada.entity), silver_of(bram.entity)
    assert "You buy a plain sword for 25 silver." in bram.type("buy sword from ada")
    assert (silver_of(ada.entity), silver_of(bram.entity)) == (mine + 25, theirs - 25)
    assert held(bram).count("plain sword") == 2
    assert "Nothing on it" in bram.type("wares")


def test_two_alike_on_a_stall_are_told_apart_by_price() -> None:
    ada, bram = shopkeeping()
    ada.simulation.world.spawn("hold.sword", ada.id)
    ada.type("leave sword for 30", "leave sword for 20")
    asked = bram.type("buy sword")
    assert "for 30" in asked
    assert "for 20" in asked
    assert "You buy a plain sword for 20 silver." in bram.type("buy sword for 20")


def test_passers_by_buy_what_is_fairly_priced_one_at_a_time() -> None:
    ada, _ = shopkeeping()
    world = ada.simulation.world
    for _ in range(5):
        world.spawn("hold.sword", ada.id)
    for _ in range(6):
        ada.type("leave sword for 1")
    stall = next(i for i in world.items("room/hold.row") if i.proto == "hold.red_stall")
    left = [len(world.items(stall.id))]
    for _ in range(8):
        ada.wait(60 * world.game.settings.ticks_per_minute)
        left.append(len(world.items(stall.id)))
    assert left[-1] < 6
    assert all(before - after <= 1 for before, after in pairwise(left))
    assert "bought your plain sword from The Red Stall" in news(ada)


def test_people_trade_silver_for_goods() -> None:
    ada, bram = heroes("Ada", "Bram")
    ada.type("take sword", "deal with bram")
    bram.type("deal with ada", "deal add 7 silver")
    ada.type("deal add sword")
    ada.wait(3)
    ada.type("deal agree")
    bram.type("deal agree")
    assert held(bram) == ["plain sword"]
    assert (silver_of(ada.entity), silver_of(bram.entity)) == (17, 3)


def test_the_post_is_on_the_square() -> None:
    ada, bram = heroes("Ada", "Bram")
    ada.type("take sword")
    ada.wait(3)
    assert "There isn't one here" in ada.type("send sword to bram")
    go("hold.square", ada, bram)
    ada.type("send sword to bram", "send 5 silver to bram")
    bram.type("collect parcels")
    assert held(bram) == ["plain sword"]
    assert silver_of(bram.entity) == 15


def test_everything_that_can_be_let_can_be_lived_in() -> None:
    ada, bram = heroes("Ada", "Bram")
    pay(ada.entity, 1000)
    for room, name, way in (
        ("hold.hearth", "The Loft", "up"),
        ("hold.lane", "The Weaver's House", "southeast"),
        ("hold.yard", "The Muster Hall", "southwest"),
    ):
        go(room, ada, bram)
        assert "locked" in ada.type(way)
        assert "is yours" in ada.type(f"home take {name}")
        ada.type(way)
        assert ada.entity.place != bram.entity.place
        assert "aren't a guest" in bram.type(way)
    assert health(ada) > 0


def test_a_guild_keeps_silver_and_ore_apart() -> None:
    ada, bram = heroes("Ada", "Bram")
    world = ada.simulation.world
    ada.type("guild found The Lamplighters", "guild invite bram")
    bram.type("guild join")
    for _ in range(6):
        world.spawn("craft.silver_ore", bram.id)
    go("hold.square", ada, bram)
    pay(bram.entity, 40)
    assert "You put 5 silver" in bram.type("guild deposit 5 silver")
    assert "You put 5 lumps of silver ore" in bram.type("guild deposit 5 silver ore")
    assert "You take 2 lumps of silver ore" in ada.type("guild withdraw 2 ore")
    assert "Bram put in 5 lumps of silver ore" in ada.type("guild bank")


def test_nobody_in_the_valley_remembers_a_deleted_character() -> None:
    ada, bram = heroes("Ada", "Bram")
    world = ada.simulation.world
    ada.type("take sword", "take sword", "hold sword", "talk to ide", "bye", "ask ide about wolf")
    go("hold.smithy", ada, bram)
    pay(ada.entity, 200)
    ada.type("leave sword for 90", "work", "accept", "give sword to bera")
    go("pass.thicket", ada, bram)
    bram.type("attack wolf")
    ada.type("attack wolf")
    ada.wait(12)
    go("hold.row", ada)
    ada.type("home take red stall")
    ada.wait(700)
    assert traces(ada.simulation, ada.id)
    forget(ada, by=bram)
    assert world.get(ada.id) is None
    assert traces(ada.simulation, ada.id) == []
    bram.wait(120)


def guild(*names: str) -> list[Typist]:
    """These players, in one party and one guild."""
    everyone = heroes(*names)
    everyone[0].type("guild found The Gulls")
    for other in everyone[1:]:
        everyone[0].type(f"guild invite {other.name}")
        other.type("guild join")
    return everyone


def test_a_guild_that_kills_something_together_has_killed_one() -> None:
    ada, bram, cy = guild("Ada", "Bram", "Cy")
    ada.type("guild project the road made safe")
    ada.wait(6)
    go("pass.thicket", ada, bram, cy)
    world, beast = ada.simulation.world, wolf(ada)
    assert beast
    hurt(world, beast, 999, bram.entity)
    world.settle()
    assert "1 of 25" in cy.type("guild projects")


def test_every_project_can_be_finished_and_the_hall_shows_it() -> None:
    ada, bram = guild("Ada", "Bram")
    world = ada.simulation.world
    group = group_of(world, ada.entity, "guild")
    assert group
    left = dict(world.content.all(Project))
    pay(ada.entity, 5000)
    while left:
        now = next(ref for ref, p in left.items() if p.after is None or p.after not in left)
        project = left.pop(now)
        ada.type(f"guild project {project.name}")
        for index, ask in enumerate(project.asks):
            if ask.money:
                go("hold.muster", ada)
                ada.type(f"guild give {ask.money} silver")
            elif ask.goal is None and ask.item:
                go("hold.muster", ada)
                for _ in range(ask.count):
                    world.spawn(ask.item, ada.id)
                ada.type(f"guild give all {world.content.need(Item, ask.item).name}")
            else:
                advance(world, group, project, index, ask.count)
        assert now in group.finished, project.name
        go(ada.place, bram)
        assert bram.type("look at ada").count(project.fame) == 1
    go("hold.muster", bram)
    hall = bram.type("look")
    assert "Over the grate hang a tusk" in hall
    assert "the town would be glad" not in hall
    assert number(world, bram.entity, "health") >= 20
