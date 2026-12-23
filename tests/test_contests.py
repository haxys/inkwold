"""What two factions both want, and how players decide which of them has it."""

from __future__ import annotations

from engine.api import holder, number, standing_of
from engine.play.factions.contest import Contests
from tests.fair_game import gather, news
from tests.support import Typist
from tests.test_factions import do, holds, pigs
from tests.test_property import pass_days


def goats(by: int) -> dict[str, object]:
    return {"standing": {"faction": "fair.goats", "by": by}}


def lead(who: Typist) -> int:
    return who.simulation.world.part(Contests).leads.get("fair.ground", 0)


def test_what_is_done_for_one_side_counts_up_to_a_point() -> None:
    (ada,) = gather("Ada")
    do(ada, pigs(8))
    assert lead(ada) == 8
    do(ada, pigs(500))
    assert lead(ada) == 28, "one great deed doesn't settle it"
    do(ada, goats(10))
    assert lead(ada) == 18
    do(ada, goats(-10))
    assert lead(ada) == 18, "crossing one is no help to the other"


def test_everyone_hears_and_everyone_sees_it() -> None:
    ada, bram = gather("Ada", "Bram")
    for _ in range(3):
        do(ada, pigs(20))
    assert "The good ground is full of pigs." in news(bram)
    assert holder(ada.simulation.world, "fair.ground") == "fair.pigs"
    assert holds(bram, {"holds": {"contest": "fair.ground", "faction": "fair.pigs"}})
    assert "Pigs look over the hurdles" in bram.type("north")
    sheet = bram.type("factions")
    assert "The Pig Fanciers' Union have it: It is all mud." in sheet
    assert "If the Goat Society had it: It is all bare." in sheet


def test_the_other_side_has_to_do_as_much_again() -> None:
    ada, bram = gather("Ada", "Bram")
    for _ in range(3):
        do(ada, pigs(20))
    ranks = standing_of(ada.entity, "fair.pigs")
    for _ in range(2):
        do(bram, goats(20))
    assert holder(ada.simulation.world, "fair.ground") == "fair.pigs"
    do(bram, goats(20))
    assert "Nobody has the good ground." in news(ada)
    for _ in range(2):
        do(bram, goats(20))
    assert "The good ground is full of goats." in news(ada)
    assert standing_of(ada.entity, "fair.pigs") == ranks, "nobody loses by what others do"


def test_members_have_something_from_it_while_it_lasts() -> None:
    ada, bram = gather("Ada", "Bram")
    world = ada.simulation.world
    do(ada, {"join_faction": "fair.pigs"})
    before = [number(world, who.entity, "capacity") for who in (ada, bram)]
    for _ in range(3):
        do(bram, pigs(20))
    after = [number(world, who.entity, "capacity") for who in (ada, bram)]
    assert after == [before[0] + 3, before[1]]


def test_it_is_forgotten_a_little_every_day() -> None:
    (ada,) = gather("Ada")
    for _ in range(3):
        do(ada, pigs(20))
    pass_days(ada, 4)
    assert lead(ada) == 30
    assert holder(ada.simulation.world, "fair.ground") == "fair.pigs"
    pass_days(ada, 6)
    assert lead(ada) == 0
    assert holder(ada.simulation.world, "fair.ground") == ""
