"""Two players exchanging things, once both agree."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from engine.inputs import Leave
from tests.fair_game import gather, news, tokens
from tests.support import Typist
from tests.test_mail import held


def trading() -> list[Typist]:
    """Ada, with an apple, and Bram, with a pig, who have begun to trade."""
    both = ada, bram = gather("Ada", "Bram")
    world = ada.simulation.world
    world.spawn("fair.apple", ada.id)
    world.spawn("fair.pig", bram.id)
    ada.type("trade with Bram")
    bram.type("trade with Ada")
    for one in both:
        one.lines.clear()
    return both


def test_it_takes_two_to_begin() -> None:
    ada, bram, cy = gather("Ada", "Bram", "Cy")
    assert "You ask Bram to trade." in ada.type("deal with bram")
    assert "Ada would like to trade with you. Trade" in news(bram)
    assert "You aren't trading" in bram.type("deal add 5 tokens")
    assert "Trading with Ada" in bram.type("deal with ada")
    assert "Trading with Bram" in news(ada)
    assert "trading with somebody else" in cy.type("deal with ada")
    assert "“Deal stop” ends that" in ada.type("deal with cy")


def test_both_agree_and_everything_moves_at_once() -> None:
    ada, bram = trading()
    ada.type("deal add apple", "deal add 20 tokens")
    assert "Bram hands over" in ada.type("deal")
    bram.type("deal add pig")
    shown = news(ada)
    assert "a prize pig" in shown
    ada.wait(3)
    assert "It is up to Bram now." in ada.type("deal agree")
    assert held(ada) == ["apple"]
    bram.type("deal agree")
    assert (held(ada), held(bram)) == (["prize pig"], ["apple"])
    assert (tokens(ada), tokens(bram)) == (30, 70)
    assert "Bram hands you a prize pig." in news(ada)
    assert "You aren't trading" in ada.type("deal")


def test_a_change_undoes_what_was_agreed() -> None:
    ada, bram = trading()
    ada.type("deal add 20 tokens")
    ada.wait(3)
    bram.type("deal agree")
    ada.type("deal remove tokens", "deal add 2 tokens")
    assert "only just changed it" in bram.type("deal agree")
    ada.type("deal agree")
    assert tokens(ada) == 50
    ada.wait(3)
    bram.type("deal agree")
    assert tokens(ada) == 48


def test_leaving_calls_it_off() -> None:
    ada, bram = trading()
    ada.type("deal add apple", "north")
    assert "The trade with Ada is off." in news(bram)
    assert "You aren't trading" in bram.type("deal agree")
    bram.type("north", "deal with ada")
    ada.type("deal with bram")
    ada.simulation.apply(Leave(player=ada.id))
    assert "You aren't trading" in bram.type("deal")


def test_what_has_gone_cannot_be_traded() -> None:
    ada, bram = trading()
    ada.type("deal add apple", "deal add 50 tokens")
    ada.wait(3)
    ada.type("deal agree", "drop apple")
    assert "Ada no longer has everything" in bram.type("deal agree")
    assert held(bram) == ["prize pig"]


def test_nobody_is_handed_more_than_they_can_carry() -> None:
    ada, bram = trading()
    world = ada.simulation.world
    while ada.simulation.world.game.settings.capacity - 9 > 9 * held(bram).count("prize pig"):
        world.spawn("fair.pig", bram.id)
    while "couldn't carry" not in ada.type("take apple") and len(held(ada)) < 60:
        if "Put something down" in ada.lines[-1].plain:
            break
    bram.type("deal add pig")
    bram.wait(3)
    ada.type("deal agree")
    assert "couldn't carry it all" in ada.type("deal agree")


def test_an_empty_trade_is_no_trade() -> None:
    ada, _ = trading()
    assert "nothing in it" in ada.type("deal agree")
    assert "is off" in ada.type("deal stop")
    assert "You aren't trading" in ada.type("deal stop")


WORDS = [
    "deal with {}",
    "deal add apple",
    "deal add pig",
    "deal add sack",
    "deal add 7 tokens",
    "deal remove apple",
    "deal remove money",
    "deal agree",
    "deal agree",
    "deal stop",
    "drop apple",
    "take apple",
    "put apple in sack",
    "wait",
    "north",
    "south",
]


@settings(max_examples=40, deadline=None)
@given(st.lists(st.tuples(st.booleans(), st.sampled_from(WORDS)), max_size=40))
def test_nothing_is_made_or_lost(steps: list[tuple[bool, str]]) -> None:
    ada, bram = trading()
    world = ada.simulation.world
    world.spawn("fair.sack", ada.id)
    pigs = [e for e in world.of_kind("item") if e.proto in ("fair.pig", "fair.sack")]
    for first, words in steps:
        who, other = (ada, bram) if first else (bram, ada)
        who.type(words.format(other.name))
        if words == "wait":
            who.wait(3)
        assert tokens(ada) + tokens(bram) == 100
        assert min(tokens(ada), tokens(bram)) >= 0
        assert all(world.where(item) for item in pigs)
