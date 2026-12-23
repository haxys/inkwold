"""What a club keeps together, and who may take it out again."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.api import Game, GroupKind, Settings, deeds, group_of, letters_of
from engine.play.groups.bank import kept
from engine.simulation import Simulation
from tests.fair_game import fair, news, tokens
from tests.support import Typist
from tests.test_farewell import forget
from tests.test_groups import club
from tests.test_mail import held
from tests.test_property import pass_days


def bank(who: Typist) -> tuple[int, list[str]]:
    """The money and things in the club's bank."""
    world = who.simulation.world
    group = group_of(world, who.entity, "club")
    assert group
    return group.money, [world.name(item) for item in kept(world, "club/1")]


def apples(who: Typist, count: int) -> None:
    for _ in range(count):
        who.simulation.world.spawn("fair.apple", who.id)


def at_the_office(*names: str) -> list[Typist]:
    everyone = club(*names)
    for one in everyone:
        one.type("east")
        one.lines.clear()
    return everyone


def test_anyone_puts_in_and_officers_take_out() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    apples(bram, 3)
    assert "You put 20 tokens into the bank" in bram.type("club deposit 20 tokens")
    assert "You put 2 apples into the bank" in bram.type("club deposit 2 apples")
    assert (tokens(bram), held(bram)) == (30, ["apple"])
    assert bank(ada) == (20, ["apple", "apple"])
    assert "Only its leader and officers" in bram.type("club withdraw apple")
    assert "Only its leader and officers" in bram.type("club withdraw 5 tokens")
    assert "You take an apple" in ada.type("club withdraw apple")
    assert "You take 15 tokens" in ada.type("club withdraw 15 tokens")
    assert "The bank has only 5 tokens." in ada.type("club withdraw 6 tokens")
    ada.type("club officer bram")
    assert "You take an apple" in bram.type("club withdraw apple")
    assert bank(ada) == (5, [])


def test_the_leader_can_open_it_to_everyone() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    ada.type("club deposit 20 tokens")
    assert "its leader" in bram.type("club bank open")
    assert "Everyone in it can take" in ada.type("club bank open")
    assert "You take 5 tokens" in bram.type("club withdraw 5 tokens")
    ada.type("club bank close")
    assert "Only its leader" in bram.type("club withdraw 5 tokens")


def test_it_is_used_where_there_is_one_and_seen_from_anywhere() -> None:
    ada, bram = club("Ada", "Bram")
    assert "go to The Post Tent" in ada.type("club deposit 5 tokens")
    ada.type("east", "club deposit 5 tokens", "west")
    assert "go to The Post Tent" in ada.type("club withdraw 5 tokens")
    seen = bram.type("club bank")
    assert "The bank of The Pig Fanciers" in seen
    assert "Money: 5 tokens." in seen
    assert "Ada put in 5 tokens" in seen
    assert "Take one" not in seen


def test_it_holds_only_so_much_and_nothing_is_lost() -> None:
    ada, _ = at_the_office("Ada", "Bram")
    apples(ada, 10)
    said = ada.type("club deposit all apples")
    assert "The bank is full. It holds 8 things." in said
    assert "You put 8 apples" in said
    assert held(ada) == ["apple", "apple"]
    assert "The bank is full" in ada.type("club deposit apple")
    assert "There are 8 to choose from" in ada.type("club withdraw 9 apples")
    apples(ada, 4)
    ada.simulation.world.spawn("fair.pig", ada.id)
    ada.type("club withdraw all apples")
    assert len(bank(ada)[1]) + held(ada).count("apple") == 14


@pytest.mark.parametrize(
    "words", ["club deposit 0 tokens", "club deposit 51 tokens", "club withdraw 0 tokens"]
)
def test_an_amount_there_is_not_moves_nothing(words: str) -> None:
    ada, _ = at_the_office("Ada", "Bram")
    ada.type("club deposit 10 tokens", words.replace("51", "41"))
    assert tokens(ada) + bank(ada)[0] == 50
    assert bank(ada)[0] == 10


def test_outsiders_have_no_part_in_it() -> None:
    from tests.fair_game import gather

    ada, bram = gather("Ada", "Bram")
    ada.type("club found The Pig Fanciers", "east")
    for words in ("club bank", "club deposit 5 tokens", "club withdraw 5 tokens"):
        assert "You aren't in a club" in bram.type(words)


def test_ending_it_sends_everything_to_the_leader() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    apples(ada, 2)
    ada.type("club deposit all apples", "club deposit 10 tokens", "club disband the pig fanciers")
    assert "what The Pig Fanciers had in its bank" in letters_of(ada.entity)[-1].words
    ada.type("mail collect")
    assert held(ada) == ["apple", "apple"]
    assert tokens(ada) == 50
    assert not letters_of(bram.entity)


def test_the_last_to_leave_is_sent_what_is_left() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    ada.type("club deposit 10 tokens", "club leave")
    bram.type("club leave", "mail collect")
    assert (tokens(ada), tokens(bram)) == (40, 60)


def test_deleting_the_last_of_it_leaves_nothing_behind() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    apples(ada, 2)
    ada.type("club deposit all apples")
    before = len([e for e in ada.simulation.world.of_kind("item") if e.proto == "fair.apple"])
    bram.type("club leave")
    forget(ada, by=bram)
    world = bram.simulation.world
    assert len([e for e in world.of_kind("item") if e.proto == "fair.apple"]) == before - 2


def test_it_can_pay_the_rent_on_what_is_shared() -> None:
    ada, bram = club("Ada", "Bram")
    ada.type("home take loft", "east", "club deposit 15 tokens", "west")
    assert "isn't shared with a club" in ada.type("home pay loft from club")
    ada.type("home share with club")
    assert "leader and officers" in bram.type("home pay loft from club")
    ada.type("club officer bram")
    assert "is paid for" in bram.type("home pay loft from club")
    assert bank(ada)[0] == 5
    assert "only 5 tokens in the bank" in bram.type("home pay loft from club")
    assert "Bram paid 10 tokens for The Hay Loft" in ada.type("club bank")
    pass_days(ada, 3)
    assert deeds(ada.simulation.world)


def test_it_is_saved() -> None:
    ada, _ = at_the_office("Ada", "Bram")
    apples(ada, 2)
    ada.type("club deposit all apples", "club deposit 10 tokens", "club bank open")
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    again = Simulation.restore(*fair(), saved)
    assert again.world.digest() == ada.simulation.world.digest()
    assert len(kept(again.world, "club/1")) == 2


def test_a_bank_needs_a_group_that_lasts_and_mail() -> None:
    game = Game("x", "X", Path(), Settings("a.b"))
    with pytest.raises(ValueError, match="allow_mail first"):
        game.allow_groups(GroupKind("club", lasting=True, bank=5))
    game.allow_mail()
    with pytest.raises(ValueError, match="needs to last"):
        game.allow_groups(GroupKind("crew", bank=5))


def test_officers_hear_nothing_until_they_look() -> None:
    ada, bram = at_the_office("Ada", "Bram")
    news(ada)
    bram.type("club deposit 5 tokens")
    assert news(ada) == ""
