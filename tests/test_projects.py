"""What a club works towards together, and what comes of it."""

from __future__ import annotations

import pytest

from engine.api import Game, GroupKind, Settings, group_of, number
from tests.fair_game import news, tokens
from tests.support import Typist
from tests.test_group_bank import apples
from tests.test_groups import club
from tests.test_mail import held


@pytest.fixture
def pair() -> list[Typist]:
    """The leader of a club and an ordinary member, in the post tent, with a stage to build."""
    everyone = club("Ada", "Bram")
    everyone[0].type("club project a stage")
    for one in everyone:
        one.type("east")
        one.lines.clear()
    return everyone


def progress(who: Typist) -> list[int]:
    group = group_of(who.simulation.world, who.entity, "club")
    assert group
    return [group.progress.get(f"fair.stage/{i}", 0) for i in range(3)]


def finish(ada: Typist, bram: Typist) -> None:
    ada.type("club give 50 tokens")
    bram.type("club give 50 tokens")
    apples(bram, 3)
    bram.type("club give all apples", "west", "north", "south", "north", "south", "north", "south")
    ada.type("west", "north")


def test_the_leader_chooses_and_everyone_hears() -> None:
    ada, bram = club("Ada", "Bram")
    for one in (ada, bram):
        one.lines.clear()
    assert "Its leader and officers choose" in bram.type("club project a sign")
    assert "aren't working towards anything" in ada.type("club give 5 tokens")
    ada.type("club project a stage")
    assert "Ada has set you all to work on this" in news(bram)
    sheet = bram.type("club projects")
    assert "Nobody can see the pigs" in sheet
    assert "0 of 60" in sheet
    assert "Where is everyone" not in sheet, "the rest is for those who choose"
    assert "Where is everyone" in ada.type("club projects")
    assert "no project called" in ada.type("club project a band"), "there is no stage for it yet"


def test_money_and_things_are_handed_in_and_never_too_many(pair: list[Typist]) -> None:
    ada, bram = pair
    assert "You give 50 tokens towards A Stage" in ada.type("club give 50 tokens")
    assert "You give 10 tokens" in bram.type("club give 50 tokens")
    assert (tokens(ada), tokens(bram)) == (0, 40)
    assert "That is all of it: 60 tokens" in news(ada)
    assert "needs no more money" in bram.type("club give 5 tokens")
    apples(bram, 5)
    bram.type("club give 2 apples")
    assert "You give an apple" in bram.type("club give all apples")
    assert held(bram) == ["apple", "apple"]
    assert progress(ada) == [60, 3, 0]


def test_only_what_is_wanted_is_taken_and_only_at_the_bank(pair: list[Typist]) -> None:
    ada, bram = pair
    ada.simulation.world.spawn("fair.rosette", ada.id)
    assert "no use for a rosette" in ada.type("club give rosette")
    bram.type("west")
    assert "go to The Post Tent" in bram.type("club give 5 tokens")


def test_what_members_do_counts_for_all_of_them(pair: list[Typist]) -> None:
    ada, bram = pair
    for one in pair:
        one.type("west", "north", "south", "north")
    assert progress(ada) == [0, 0, 4]
    assert "That is all of it: Go to The Pen" in news(bram)


def test_a_finished_project_helps_everyone_who_belongs(pair: list[Typist]) -> None:
    ada, bram = pair
    world = ada.simulation.world
    before = number(world, bram.entity, "capacity")
    finish(ada, bram)
    assert "Finished. You can see the pigs from the back. You can carry more." in news(bram)
    assert number(world, bram.entity, "capacity") == before + 7
    assert "who built the stage" in ada.type("look at bram") + bram.type("north", "look at ada")
    assert "A Band" in ada.type("club projects")
    rule = world.game.rules.parse_conditions({"project_done": "fair.stage"})[0]
    assert rule.test(world.context(bram.entity))
    bram.type("club leave for good", "club leave")
    if group_of(world, bram.entity, "club") is None:
        assert number(world, bram.entity, "capacity") == before


def test_work_on_something_else_is_not_lost(pair: list[Typist]) -> None:
    ada, _ = pair
    ada.type("club give 20 tokens", "club project a sign", "club give 5 tokens")
    ada.type("club project a stage")
    assert progress(ada)[0] == 20


def test_a_kind_without_a_bank_can_have_none(tmp_path: object) -> None:
    from pathlib import Path

    game = Game("odd", "Odd", Path(str(tmp_path)), Settings("odd.room"))
    with pytest.raises(ValueError, match="needs a bank"):
        game.allow_groups(GroupKind("club", lasting=True, projects=True))
