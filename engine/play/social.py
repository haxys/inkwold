"""Talking to other players, and being seen."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.parsing.commands import Refused, Turn, command
from engine.text import PRONOUNS, Line, Span, join, mention, speech, text
from engine.world import events as ev
from engine.world.components import Authority
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

MAX_SPEECH = 300


def check_may_speak(turn: Turn) -> None:
    """Stop here, and say so, if an administrator has silenced someone."""
    authority = turn.player.get(Authority)
    if authority and authority.muted_until > turn.world.tick:
        raise Refused("You can't speak just now; an administrator has muted you.")


@command(
    "say",
    "{words:words}",
    help="Speak to everyone here.",
    verbs=["speak"],
    group="People",
    details="A line that starts with a quote mark is speech too: 'hello.",
    examples=["say Hello, everyone."],
)
def say(turn: Turn) -> None:
    check_may_speak(turn)
    words = turn.text("words")[:MAX_SPEECH]
    turn.world.emit(ev.Said(actor=turn.player.id, place=turn.here.id, words=words))


@command(
    "whisper",
    "to {who:character} {words:words}",
    "{who:character} {words:words}",
    help="Say something only one person here can hear.",
    group="People",
)
def whisper(turn: Turn) -> None:
    check_may_speak(turn)
    who = turn.entity("who")
    turn.world.emit(
        ev.Said(
            actor=turn.player.id,
            to=(turn.player.id, who.id),
            listener=who.id,
            words=turn.text("words")[:MAX_SPEECH],
            volume="whisper",
        )
    )


@command(
    "message",
    "{who:anyone} {words:words}",
    help="Send private words to a connected player, wherever they are.",
    verbs=["msg", "dm", "page"],
    group="People",
)
def message(turn: Turn) -> None:
    check_may_speak(turn)
    who, words = turn.entity("who"), turn.text("words")[:MAX_SPEECH]
    world = turn.world
    for reader, lead, other in ((turn.player, "To ", who), (who, "From ", turn.player)):
        spans: list[Span] = [
            text(lead),
            to_message(world, other),
            text(": "),
            speech(words),
        ]
        world.show(reader, Line("message", spans, "speech", {"actor": turn.player.id}))


def to_message(world: World, player: Entity) -> Span:
    """A player's name, which begins a message to them when it is chosen."""
    name = world.name(player)
    return mention(name, player.id, "player", f"message {name} ")


@command(
    "emote",
    "{words:words}",
    help="Describe yourself doing something.",
    verbs=["me", "pose", "act"],
    group="People",
    details="Your name goes first: “emote shivers” shows “Ada shivers.” "
    "A line that starts with a colon does the same.",
    examples=["emote shivers"],
)
def emote(turn: Turn) -> None:
    check_may_speak(turn)
    words = turn.text("words")[:MAX_SPEECH]
    turn.world.emit(ev.Emoted(actor=turn.player.id, place=turn.here.id, words=words))


@command("who", help="List the players who are awake.", verbs=["players"], group="People")
def who(turn: Turn) -> None:
    world = turn.world
    people = sorted(world.players(), key=world.name)
    names = [[to_message(world, p)] for p in people]
    count = "One person is" if len(people) == 1 else f"{len(people)} people are"
    turn.show(Line("who", [text(f"{count} awake: "), *join(names), text(".")]))


@command(
    "pronouns",
    "{word:word}",
    help="Choose the pronouns others read for you: they, she, he or it.",
    group="People",
    examples=["pronouns they"],
)
def pronouns(turn: Turn) -> None:
    chosen = turn.text("word").lower().split("/")[0]
    if chosen not in PRONOUNS:
        turn.tell("Choose they, she, he or it.")
        return
    turn.player.vars["pronouns"] = chosen
    turn.tell(f"Others will now read “{chosen}” for you.")


@command(
    "describe",
    "me as {words:words}",
    "{words:words}",
    help="Set what others see when they look at you.",
    verbs=["describe myself as"],
    group="People",
    examples=["describe me as A tall figure in a patched coat."],
)
def describe(turn: Turn) -> None:
    turn.player.vars["description"] = turn.text("words")[:MAX_SPEECH]
    turn.tell("That's what people will see.")


def install(game: Game) -> None:
    for item in (say, whisper, message, emote, who, pronouns, describe):
        game.add_command(item)
