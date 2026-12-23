"""Rooms and chests that are a player's own, for as long as they are paid for."""

from __future__ import annotations

from pathlib import Path

import pytest

from engine.api import Game, Settings, deeds, letters_of
from engine.content.contentset import Change
from engine.inputs import Leave
from tests.fair_game import fair, gather, news, tokens
from tests.support import Typist
from tests.test_mail import held

DAY = 1440


def pass_days(who: Typist, days: float) -> None:
    """Let time go by without playing through it."""
    world = who.simulation.world
    world.tick += int(days * DAY) // 30 * 30 - 1
    who.wait(31)


def test_a_door_is_shut_until_someone_takes_it() -> None:
    ada, bram = gather("Ada", "Bram")
    assert "The Hay Loft is locked." in ada.type("up")
    listed = ada.type("home")
    assert "The Hay Loft: Dry, and smells of summer. 10 tokens for 2 days. Take it" in listed
    assert "The Hay Loft is yours for 2 days." in ada.type("home take hay loft")
    assert tokens(ada) == 40
    assert "Ada takes The Hay Loft for their own." in news(bram)
    ada.type("up")
    assert ada.entity.place == "room/fair.loft"
    assert "is Ada's, and you aren't a guest" in bram.type("up")
    assert "is Ada's already" in bram.type("home take loft")


def test_it_is_taken_from_outside_and_paid_for() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("north")
    assert "go to The Field" in ada.type("home take loft")
    bram.type("east", "send 45 tokens to ada", "west")
    assert "You have only 5 tokens." in bram.type("home take loft")
    assert not deeds(ada.simulation.world)


def test_guests_come_and_go_until_they_may_not() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("home take loft", "home invite bram")
    assert "Ada lets you into The Hay Loft." in news(bram)
    bram.type("up", "east")
    assert bram.entity.place == "room/fair.nook"
    assert "Bram can't come into" in ada.type("home remove bram")
    assert bram.entity.place == "room/fair.field"
    assert "isn't a guest" in ada.type("home remove bram")


def test_it_can_be_shared_with_a_club() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("home take loft", "club found The Pig Fanciers", "club invite bram")
    bram.type("club join")
    assert "aren't a guest" in bram.type("up")
    ada.type("home share with club")
    bram.type("up")
    assert bram.entity.place == "room/fair.loft"
    assert "everyone in your club" in ada.type("home")
    ada.type("home share club")
    assert bram.entity.place == "room/fair.field"
    assert "share it with your club" in ada.type("home share crew")


def test_a_chest_is_for_its_owner_and_guests() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("take apple")
    assert "isn't yours to put things in" in ada.type("put apple in locker")
    assert "is yours." in ada.type("home take locker")
    ada.type("put apple in locker")
    assert held(ada) == []
    assert "That is Ada's." in bram.type("take apple from locker")
    assert "It is Ada's." in bram.type("look at locker")
    ada.type("home invite bram")
    bram.type("take apple from locker")
    assert held(bram) == ["apple"]
    assert "for good" in ada.type("home pay")


def test_there_is_only_so_much_room() -> None:
    ada, _ = gather("Ada", "Bram")
    ada.type("home take loft")
    for _ in range(4):
        ada.type("take apple")
    ada.type("up")
    ada.type("drop apple", "drop apple", "drop apple")
    assert "holds 3 things" in ada.type("drop apple")


def test_when_the_rent_runs_out_everything_is_sent_back() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("take apple", "home take loft", "home invite bram", "up", "drop apple")
    bram.type("up")
    ada.simulation.apply(Leave(player=ada.id))
    pass_days(bram, 1.7)
    assert ["This is yours for 1 day more" in one.words for one in letters_of(ada.entity)] == [True]
    pass_days(bram, 0.4)
    world = ada.simulation.world
    assert not deeds(world)
    assert "Ada arrives" not in news(bram), "someone asleep is carried out quietly"
    assert bram.entity.place == ada.entity.place == "room/fair.field"
    last = letters_of(ada.entity)[-1]
    assert [world.name(item) for item in world.items(last.inside)] == ["apple"]
    assert "lantern" in [world.name(item) for item in world.items("room/fair.loft")]


def test_paying_keeps_it_but_not_for_ever_ahead() -> None:
    ada, _ = gather("Ada", "Bram")
    ada.type("home take loft")
    assert "for another 4 days" in ada.type("home pay")
    ada.type("home pay", "home pay")
    assert "far enough ahead" in ada.type("home pay")
    assert tokens(ada) == 10
    pass_days(ada, 5)
    assert deeds(ada.simulation.world)


def test_it_can_be_given_up() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("home take loft", "take apple", "up", "drop apple")
    assert "no longer yours" in ada.type("home give up loft")
    assert ada.entity.place == "room/fair.field"
    assert "is yours for 2 days" in bram.type("home take loft")


def test_removing_it_from_the_world_leaves_no_deed() -> None:
    ada, _ = gather("Ada", "Bram")
    ada.type("home take loft")
    ada.simulation.world.adopt(fair()[1].patched([Change("property", "fair.loft", None)])[0])
    ada.wait(30)
    assert not deeds(ada.simulation.world)
    assert "is locked" not in ada.type("up")


@pytest.mark.parametrize(
    ("raw", "fault"),
    [
        ({}, "needs 'rooms', a 'chest' or both"),
        ({"rooms": ["fair.field"]}, "stand outside"),
        ({"chest": "fair.crate"}, "fixed so that it can't be carried off"),
    ],
)
def test_mistakes_in_a_property_are_explained(raw: dict[str, object], fault: str) -> None:
    whole = {"name": "X", "at": "fair.field", "price": 1} | raw
    edited, _ = fair()[1].patched([Change("property", "fair.x", whole)])
    assert fault in str(edited.check_links())


def test_property_needs_mail() -> None:
    with pytest.raises(ValueError, match="allow_mail"):
        Game("x", "X", Path(), Settings("a.b")).allow_property()
