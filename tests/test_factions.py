"""Factions: what they think of someone, and what belonging to one brings."""

from __future__ import annotations

import json

from engine.api import faction_of, number, rank_of, standing_of
from engine.content.contentset import Change
from engine.simulation import Simulation
from tests.fair_game import fair, gather, news
from tests.support import Typist


def do(who: Typist, *effects: object) -> str:
    """Have content do something to a player."""
    world = who.simulation.world
    who.lines.clear()
    for effect in effects:
        for each in world.game.rules.parse_effects(effect):
            each.apply(world.context(who.entity))
    who.wait(1)
    return news(who)


def holds(who: Typist, rule: object) -> bool:
    world = who.simulation.world
    return all(c.test(world.context(who.entity)) for c in world.game.rules.parse_conditions(rule))


def pigs(by: int) -> dict[str, object]:
    return {"standing": {"faction": "fair.pigs", "by": by}}


def test_helping_one_costs_something_with_its_rival() -> None:
    (ada,) = gather("Ada")
    said = do(ada, pigs(20))
    assert "Your standing with the Pig Fanciers' Union is 20 now." in said
    assert "Your standing with the Goat Society is down to -10." in said
    do(ada, pigs(-5))
    assert standing_of(ada.entity, "fair.pigs") == 15
    assert standing_of(ada.entity, "fair.goats") == -10, "crossing one is no help to the other"


def test_standing_has_a_top_and_a_bottom() -> None:
    (ada,) = gather("Ada")
    do(ada, pigs(900), pigs(900))
    assert standing_of(ada.entity, "fair.pigs") == 1000
    assert standing_of(ada.entity, "fair.goats") == -100
    assert do(ada, pigs(5)) == "", "nothing changed, so nothing is said"


def test_a_member_rises_and_is_lent_what_the_rank_brings() -> None:
    (ada,) = gather("Ada")
    world = ada.simulation.world
    before = number(world, ada.entity, "capacity")
    do(ada, pigs(60))
    assert number(world, ada.entity, "capacity") == before, "only for members"
    assert "You are a Swineherd." in do(ada, {"join_faction": "fair.pigs"})
    assert number(world, ada.entity, "capacity") == before + 10
    assert "You are a Judge now." in do(ada, pigs(40))
    assert number(world, ada.entity, "capacity") == before + 25
    assert "You have come down" in do(ada, pigs(-60))
    assert number(world, ada.entity, "capacity") == before


def test_someone_belongs_to_one_at_a_time() -> None:
    (ada,) = gather("Ada")
    world = ada.simulation.world
    do(ada, pigs(60), {"join_faction": "fair.pigs"}, {"join_faction": "fair.goats"})
    faction, rank = faction_of(world, ada.entity), rank_of(world, ada.entity)
    assert faction
    assert rank
    assert (faction.id, rank.name) == ("fair.goats", "Friend")
    assert standing_of(ada.entity, "fair.pigs") == 30
    assert "“faction leave for good”" in ada.type("faction leave")
    assert "You no longer belong to the Goat Society." in ada.type("faction leave for good")
    assert "You don't belong to any." in ada.type("faction leave")
    assert standing_of(ada.entity, "fair.goats") == -30, "leaving never makes them think better"


def test_the_sheet_says_where_you_stand() -> None:
    ada, bram = gather("Ada", "Bram")
    assert "Look for the hurdles." in ada.type("factions")
    do(ada, pigs(20), {"join_faction": "fair.pigs"})
    seen = ada.type("factions")
    assert "You are: a Hand. You may lean on the rail." in seen
    assert "20. At 50 you will be a Swineherd. You can carry more." in seen
    assert "They are a Hand of the Pig Fanciers' Union." in bram.type("look at ada")


def test_rules_can_ask() -> None:
    (ada,) = gather("Ada")
    assert not holds(ada, "member")
    do(ada, pigs(60), {"join_faction": "fair.pigs"})
    assert holds(ada, "member")
    assert holds(ada, {"member": "fair.pigs"})
    assert holds(ada, {"member": {"faction": "fair.pigs", "rank": 2}})
    assert not holds(ada, {"member": {"faction": "fair.pigs", "rank": 3}})
    assert not holds(ada, {"member": "fair.goats"})
    assert holds(ada, {"standing": {"faction": "fair.goats", "at_least": -30}})
    assert not holds(ada, {"standing": {"faction": "fair.goats", "at_least": 0}})


def test_mistakes_are_explained() -> None:
    _, content = fair()
    wrong = {"name": "X", "summary": "x", "ranks": [{"name": "A", "at": 5}, {"name": "B", "at": 5}]}
    _, problems = content.patched([Change("faction", "fair.x", wrong)])
    assert "it is at 0" in str(problems)
    assert "more standing than the one before" in str(problems)


def test_it_is_saved_and_survives_a_faction_that_is_gone() -> None:
    (ada,) = gather("Ada")
    before = number(ada.simulation.world, ada.entity, "capacity")
    do(ada, pigs(60), {"join_faction": "fair.pigs"})
    game, content = fair()
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    assert Simulation.restore(game, content, saved).world.digest() == ada.simulation.world.digest()
    without, _ = content.patched([Change("faction", "fair.pigs", None)])
    world = Simulation.restore(game, without, saved).world
    who = world.entities[ada.id]
    assert faction_of(world, who) is None
    assert number(world, who, "capacity") == before
