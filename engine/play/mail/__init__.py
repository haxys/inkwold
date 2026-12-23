"""Mail: letters and parcels that wait for people who are away."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.mail.box import Letter, Mailbox, contents, letters_of, send_letter
from engine.play.mail.commands import PLAYER, collect, discard, mail, read_letter, send, write
from engine.play.mail.events import Posted, narrate
from engine.play.panels import Panel, Row
from engine.text import Line, link, text
from engine.world.entity import Entity
from engine.world.events import Arrived
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def _unread(who: Entity) -> str:
    """How many letters someone has yet to read, in words."""
    count = len([letter for letter in letters_of(who) if not letter.read])
    return f"{count} unread letter{'s' * (count != 1)}" if count else ""


def _greet(world: World, event: Arrived) -> None:
    who = world.get(event.actor)
    if who and (count := _unread(who)):
        world.show(who, Line("mail", [text(f"You have {count}. "), link("See", "mail")], "notice"))


def _throw_out(world: World, who: Entity) -> None:
    """What nobody will ever collect goes with whoever it was for."""
    for letter in letters_of(who):
        for item in contents(world, letter):
            world.destroy(item)


def _rows(world: World, player: Entity) -> list[Row]:
    count = _unread(player)
    return [Row("", (link(count.capitalize(), "mail"),))] if count else []


def install(game: Game) -> None:
    game.add_component("mailbox", Mailbox)
    game.add_event(Posted, narrate)
    game.add_slot(PLAYER)
    for each in (mail, read_letter, write, send, collect, discard):
        game.add_command(each)
    game.on(Arrived, _greet)
    game.on_farewell(_throw_out)
    game.add_panel(Panel("mail", "Mail", _rows, order=31))
    game.add_mechanic("mail", "Letters and parcels wait for people who are away.")


__all__ = ["Letter", "Mailbox", "Posted", "letters_of", "send_letter"]
