"""Cairnhold's four factions: getting in, getting on, and getting on the wrong side of one."""

from __future__ import annotations

import pytest

from engine.api import Allegiance, Faction, faction_of, level, number, please, standing_of
from engine.play.parsing.reader import Reader
from engine.play.routes import next_way
from engine.simulation import Simulation
from engine.world.components import Journal, QuestState
from engine.world.names import room_id
from games.cairnhold.trade.definitions import Shop
from tests.cairn import cairnhold, put
from tests.cairn_tales import fell, skilled
from tests.walker import Stuck, Walker, arrive

FACTIONS = {
    "watch.watch": ("watch.stroud", "watch.nan", "Put me down"),
    "lamps.lamps": ("lamps.perrin", "lamps.tib", "Yes, please"),
    "owls.owls": ("owls.wren", "owls.dot", "I'm in"),
    "delve.delvers": ("delve.gudrun", "delve.anders", "I'd like that"),
}

TRIALS = ("watch.irons", "lamps.wayside", "owls.borrowed", "delve.props")


@pytest.fixture
def ada() -> Walker:
    walker = arrive(Simulation(*cairnhold(), seed=1))
    walker.wait(6)
    return walker


def belong(p: Walker, faction: str, standing: int) -> None:
    p.entity.put(Allegiance({faction: standing}, faction))


def test_every_faction_has_one_rival_who_feels_the_same() -> None:
    _, content = cairnhold()
    factions = content.all(Faction)
    assert set(factions) == set(FACTIONS)
    for ref, faction in factions.items():
        (rival,) = faction.rivals
        assert ref in factions[rival].rivals


@pytest.mark.parametrize("faction", FACTIONS)
def test_a_higher_rank_lends_more_and_never_less(ada: Walker, faction: str) -> None:
    _, content = cairnhold()
    lent: dict[str, float] = {}
    for rank in content.need(Faction, faction).ranks:
        belong(ada, faction, rank.at)
        assert all(rank.lends.get(name, 0) >= by for name, by in lent.items()), rank.name
        assert sum(rank.lends.values()) > sum(lent.values()), rank.name
        lent = rank.lends
        for name in lent:
            assert number(ada.simulation.world, ada.entity, name) >= lent[name]


@pytest.mark.parametrize("faction", FACTIONS)
def test_the_second_rank_opens_a_room_with_a_shop_and_a_present(ada: Walker, faction: str) -> None:
    world = ada.simulation.world
    chief, keeper, _ = FACTIONS[faction]
    outer = (world.entities[f"npc/{chief}"].place or "").removeprefix("room/")
    belong(ada, faction, 59)
    put(ada, outer)
    with pytest.raises(Stuck):
        ada.find(keeper)
    put(ada, outer)
    belong(ada, faction, 60)
    ada.find(keeper)
    shop = next(s for s in world.content.all(Shop).values() if s.keeper == keeper)
    assert shop.name in ada.type("wares")
    before = len(world.items(ada.id))
    ada.talk(keeper, "Is there anything put by")
    ada.type("bye")
    ada.talk(keeper, "Is there anything put by")
    assert len(world.items(ada.id)) == before + 1, "one present, and only once"
    belong(ada, faction, 300)
    ada.talk(keeper, "Is there anything put by")
    assert len(world.items(ada.id)) == before + 2


@pytest.mark.parametrize("faction", FACTIONS)
def test_work_can_mend_what_a_rival_was_paid_for(ada: Walker, faction: str) -> None:
    """Nobody is shut out for good. Someone who changes sides has to work for it."""
    world = ada.simulation.world
    chief, _, join = FACTIONS[faction]
    kind = world.content.need(Faction, faction)
    (rival,) = kind.rivals
    belong(ada, rival, 0)
    please(world, ada.entity, world.content.need(Faction, rival), 300)
    assert standing_of(ada.entity, faction) == -100, "it goes no lower"
    put(ada, (world.entities[f"npc/{chief}"].place or "").removeprefix("room/"))
    with pytest.raises(Stuck):
        ada.talk(chief, join)
    ada.type("bye")
    assert "Take it on" in ada.type("work")
    please(world, ada.entity, kind, 140)
    ada.entity.need(Allegiance).standing[faction] = 40
    trial = next(ref for ref in TRIALS if ref.partition(".")[0] == kind.area)
    ada.entity.need(Journal).quests[trial] = QuestState("done", 0, "done")
    ada.talk(chief, join)
    mine = faction_of(world, ada.entity)
    assert mine
    assert mine.id == faction


def test_a_shared_place_shows_each_person_their_own_doors(ada: Walker) -> None:
    ben = arrive(ada.simulation, "Ben")
    belong(ada, "watch.watch", 60)
    for who in (ada, ben):
        put(who, "watch.house")
        who.type("north")
    assert (ada.place, ben.place) == ("watch.store", "watch.house")


def test_the_digger_leaves_people_alone_until_they_start_it(ada: Walker) -> None:
    put(ada, "deep.works")
    ada.wait(60)
    assert level(ada.simulation.world, ada.entity, "health") == 100
    assert ada.place == "deep.works"
    skilled(ada, shadow=100)
    ada.type("sneak")
    ada.type("east")
    assert ada.place == "deep.seat", "and it can be passed unseen"


def test_a_party_remembers_which_way_it_went(ada: Walker) -> None:
    """What one of them does counts for both, and both are asked about that and not the other."""
    ben = arrive(ada.simulation, "Ben")
    ada.type("party invite Ben")
    ben.type("party join")
    for who in (ada, ben):
        put(who, "mere.shore")
        who.talk("mere.una", "You look tired", "I'll go up")
        put(who, "mere.belfry")
    fell(ada, "mere.bellman")
    ada.type("ring bell")
    assert ben.stage("mere.bell") == "rang"
    for who in (ada, ben):
        put(who, "mere.shore")
        who.talk("mere.una", "Every door")
        assert who.ending("mere.bell") == "rung at last"


# --- What they fight over ---------------------------------------------------------------------

ROADS = {
    "watch.watch": ("hold.wall", "pass.cairn", "the wall road"),
    "owls.owls": ("hold.lane", "mere.reeds", "the culvert"),
    "lamps.lamps": ("pass.cairn", "moor.edge", "the lamp path"),
    "delve.delvers": ("hold.smithy", "deep.crossing", "the hoist"),
}


def win(p: Walker, faction: str) -> None:
    """Do enough for a faction that it takes what it is after."""
    world = p.simulation.world
    for _ in range(8):
        please(world, p.entity, world.content.need(Faction, faction), 30)
    p.wait(1)


def ways(p: Walker, room: str) -> set[str]:
    """Where someone standing in a room could go next."""
    put(p, room)
    world = p.simulation.world
    return set(Reader(world, p.entity).ways().values())


@pytest.mark.parametrize("ref", ROADS)
def test_the_side_that_is_ahead_opens_a_road_for_everyone(ada: Walker, ref: str) -> None:
    here, there, label = ROADS[ref]
    bea = arrive(ada.simulation, "Bea")
    assert there not in ways(bea, here)
    win(ada, ref)
    assert there in ways(bea, here)
    assert label in bea.type("look")
    assert here in ways(bea, there)
    world = ada.simulation.world
    assert next_way(world, room_id(here), room_id(there)) in {"north", "down", "up", "west"}
    (rival,) = ada.simulation.world.content.need(Faction, ref).rivals
    win(ada, rival)
    assert there not in ways(bea, here), "only one of them can have it"
    assert here not in ways(bea, there)


def test_members_of_the_side_that_is_ahead_have_something_from_it(ada: Walker) -> None:
    world = ada.simulation.world
    please(world, ada.entity, world.content.need(Faction, "watch.watch"), 1)
    ada.entity.need(Allegiance).member = "watch.watch"
    before = number(world, ada.entity, "armour")
    bea = arrive(ada.simulation, "Bea")
    win(bea, "watch.watch")
    assert number(world, ada.entity, "armour") == before + 3
    assert "The Watch have it" in ada.type("factions")
