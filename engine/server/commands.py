"""Commands about the connection itself."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.definitions import Room
from engine.inputs import Summon
from engine.play.parsing.commands import command
from engine.server import admin
from engine.server.turns import SessionTurn
from engine.text import link, near_miss, strong, text
from engine.world.components import Trip

if TYPE_CHECKING:
    from engine.game import Game

FOR_GOOD = "for good"
"""What someone adds to show that they mean to delete a character."""


@command(
    "password",
    "",
    "{attempt:words}",
    help="Set a password so you can come back from anywhere.",
    group="You",
    details="You will be asked for it separately, so it never appears on screen.",
    layer="session",
)
def password(turn: SessionTurn) -> None:
    if turn.has("attempt"):
        turn.tell("Type “password” by itself. You are asked for it separately, out of sight.")
    turn.session.client.send({"t": "ask_password"})


@command(
    "quit",
    help="Leave. Your place is kept.",
    verbs=["logout", "log out"],
    group="You",
    layer="session",
)
def quit_(turn: SessionTurn) -> None:
    session = turn.session
    if session.stranded and not session.leaving:
        session.leaving = True
        turn.tell(
            "You have no password, so you couldn't come back. Type “password” to set one, or "
            f"“quit” again to leave {session.character} for good.",
            "warning",
        )
        return
    if not session.stranded:
        turn.tell("Your place will be kept.", "quiet")
    session.dismiss("See you soon.")


@command(
    "characters",
    help="See who you can play, and change to someone else.",
    verbs=["my characters", "switch character", "change character"],
    group="You",
    details="They share one password. Whoever you aren't playing stays where you left them.",
    layer="session",
)
def characters(turn: SessionTurn) -> None:
    names = turn.session.names
    for name in sorted(names):
        if name == turn.session.character:
            turn.spans(strong(name), text(", whom you are playing now."))
        else:
            turn.spans(strong(name), text(". "), link("Play", f"play as {name}"))
    if len(names) < turn.host.game.settings.characters:
        turn.tell("To add someone, type “new character” and a name for them.", "quiet")


@command(
    "play as",
    "{name:word}",
    help="Play another of your characters.",
    verbs=["change to", "switch to"],
    group="You",
    layer="session",
)
def play_as(turn: SessionTurn) -> None:
    wanted, session = turn.text("name"), turn.session
    name = next((n for n in session.names if n.casefold() == wanted.casefold()), "")
    if not name:
        turn.tell(f"You have no character called {wanted}. “Characters” lists them.", "warning")
    elif name == session.character:
        turn.tell(f"You are {name} already.")
    else:
        session.play_as(name)


@command(
    "new character",
    "{name:word}",
    help="Begin again as someone new, and keep who you are.",
    verbs=["add character", "create character"],
    group="You",
    details="You go on with the same password, and can change back with “play as”.",
    examples=["new character Nell"],
    layer="session",
)
def new_character(turn: SessionTurn) -> None:
    session, most = turn.session, turn.host.game.settings.characters
    if session.account:
        session.play_as(turn.host.accounts.add_character(session.account, turn.text("name"), most))


@command(
    "delete character",
    "{name:word}",
    "{name:word} {sure:words}",
    help="Delete one of your characters for good, with everything they have.",
    verbs=["remove character", "retire character"],
    group="You",
    details="It can't be undone, so you are asked to say it twice. To delete whoever you are "
    "playing, play someone else first.",
    examples=["delete character Nell"],
    layer="session",
)
def delete_character(turn: SessionTurn) -> None:
    wanted, session = turn.text("name"), turn.session
    name = next((n for n in session.names if n.casefold() == wanted.casefold()), "")
    if not name:
        turn.tell(f"You have no character called {wanted}. “Characters” lists them.", "warning")
    elif name == session.character:
        turn.tell(
            f"You are {name} now. Play someone else first, with “play as” or “new character”.",
            "warning",
        )
    elif not turn.has("sure") or turn.text("sure").strip(" .!").casefold() != FOR_GOOD:
        turn.tell(
            f"This deletes {name}, and all they carry, own and have done. It can't be undone. To "
            f"go ahead, type “delete character {name} {FOR_GOOD}”.",
            "warning",
        )
    else:
        turn.host.forget(name)
        turn.tell(f"{name} is gone.", "notice")


@command(
    "goto",
    "{room:word}",
    help="Move straight to a room by its id.",
    group="Building",
    needs="builder",
    layer="session",
    examples=["goto {room}"],
)
def goto(turn: SessionTurn) -> None:
    wanted, rooms = turn.text("room"), turn.world.content.all(Room)
    if wanted not in rooms:
        words = f"There is no room called {wanted!r}{near_miss(wanted, rooms)}."
        if turn.studio.draft(turn.author, "room", wanted):
            words = (
                f"{wanted} is only a draft so far. “build playtest” lets you walk about in your "
                "drafts, and “build publish” makes them real."
            )
        turn.tell(words, "warning")
        return
    if trip := turn.player.get(Trip):
        trip.goal = ""
    turn.session.submit(Summon(player=turn.player.id, room=wanted))


def install(game: Game) -> None:
    game.add_command(password)
    game.add_command(quit_)
    for each in (characters, play_as, new_character, delete_character):
        game.add_command(each)
    admin.install(game)
    game.add_command(goto)
