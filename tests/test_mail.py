"""Letters and parcels that wait for people who are away."""

from __future__ import annotations

from engine.api import letters_of, send_letter
from engine.inputs import Authorise, Join, Leave
from tests.fair_game import gather, news, tokens
from tests.support import Typist, bench


def held(who: Typist) -> list[str]:
    world = who.simulation.world
    return [world.name(item) for item in world.items(who.id)]


def away(who: Typist) -> None:
    who.simulation.apply(Leave(player=who.id))


def back(who: Typist) -> str:
    who.lines.clear()
    who.hear(who.simulation.apply(Join(name=who.name)))
    return news(who)


def test_a_letter_waits_for_someone_who_is_away() -> None:
    ada, bram = gather("Ada", "Bram")
    away(bram)
    assert "You write to Bram." in ada.type("write to bram Meet me by the pen.")
    assert "You have 1 unread letter." in back(bram)
    assert "1. Ada: Meet me by the pen. (new) Read" in bram.type("mail")
    assert "Ada writes: Meet me by the pen." in bram.type("mail read 1")
    assert "(new)" not in bram.type("mail")
    assert "You have read everything" in bram.type("mail read")
    assert "unread" not in back(bram)


def test_someone_away_is_only_found_by_their_whole_name() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("mail write bra hello")
    assert len(letters_of(bram.entity)) == 1, "someone who is awake is easily found"
    away(bram)
    assert "nobody called “bra”" in ada.type("mail write bra hello")
    assert "nobody called “ada”" in ada.type("mail write ada hello")


def test_a_parcel_goes_from_post_office_to_post_office() -> None:
    ada, bram = gather("Ada", "Bram")
    away(bram)
    ada.type("take apple")
    assert "There isn't one here" in ada.type("send apple to Bram")
    ada.type("east")
    assert "You send the apple to Bram." in ada.type("send apple to Bram")
    assert held(ada) == []
    assert "1 unread" in back(bram)
    assert "With it: an apple. Collect it" in bram.type("mail read")
    assert "post office" in bram.type("mail collect")
    assert "still something in it" in bram.type("mail discard 1")
    bram.type("east")
    assert "You collect an apple." in bram.type("mail collect")
    assert held(bram) == ["apple"]
    assert "nothing to collect" in bram.type("mail collect")
    assert "throw it away" in bram.type("mail discard 1")
    assert "You have no letters" in bram.type("mail")


def test_money_can_be_sent_and_only_once() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("east")
    assert "You have only 50 tokens." in ada.type("send 51 tokens to bram")
    assert "Say how much" in ada.type("send 0 tokens to bram")
    ada.type("send 20 tokens to bram")
    assert (tokens(ada), tokens(bram)) == (30, 50)
    bram.type("east", "mail collect", "mail collect")
    assert (tokens(ada), tokens(bram)) == (30, 70)


def test_what_cannot_be_carried_is_kept() -> None:
    ada, bram = gather("Ada", "Bram")
    world = ada.simulation.world
    pigs = [world.spawn("fair.pig", ada.id) for _ in range(3)]
    send_letter(world, bram.entity, "The judge", "Three pigs.", pigs)
    bram.type("east")
    assert "It will be kept for you" in bram.type("mail collect")
    got = held(bram).count("prize pig")
    assert 0 < got < 3
    bram.type("drop all", "mail collect")
    assert got + held(bram).count("prize pig") >= min(3, 2 * got)


def test_nobody_can_fill_a_box() -> None:
    ada, bram = gather("Ada", "Bram")
    for number in range(5):
        ada.type(f"mail write bram {number}")
    assert "5 letters from you still to read" in ada.type("mail write bram again")
    bram.type("mail read 1")
    assert "You write" in ada.type("mail write bram again")
    ada.simulation.apply(Authorise(player=ada.id, mute_minutes=5))
    assert "muted you" in ada.type("mail write bram psst")


def test_throwing_away_all_keeps_what_matters() -> None:
    ada, bram = gather("Ada", "Bram")
    world = ada.simulation.world
    send_letter(world, bram.entity, "The judge", "Well done.", money=5)
    for words in ("one", "two"):
        ada.type(f"mail write bram {words}")
    bram.type("mail read 1", "mail read 2")
    assert "You throw away 1 and keep 2." in bram.type("mail discard all")


def test_a_game_without_mail_has_no_words_for_it() -> None:
    assert "mail" not in bench()[0].vocabulary.commands
