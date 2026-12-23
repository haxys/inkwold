"""Commands for talking to people."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.choices import offer_choices
from engine.play.dialogue import Talk, options, partner, reply_about, script, show_options, speak
from engine.play.parsing.commands import Turn, command
from engine.play.routines import rouse
from engine.world import events as ev
from engine.world.components import Choice, Conversation
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


@command(
    "talk",
    "{who:npc}",
    "",
    help="Start a conversation.",
    verbs=["talk to", "talk with", "speak to", "speak with", "chat with", "greet", "hello", "hi"],
    group="People",
    details="Choose what to say by its number, by clicking it, or by typing something close to "
    "it. “ask someone about something” raises a subject of your own.",
)
def talk(turn: Turn) -> None:
    world, npc = turn.world, turn.entity("who") if turn.has("who") else _only_one(turn)
    if npc is None:
        _ask_which(turn, "talk to", "Talk to whom?", "There's nobody here to talk to.")
        return
    conversation = Talk.between(world, turn.player, npc)
    if conversation is None:
        turn.tell(f"{world.name(npc)} has nothing to say.")
        return
    rouse(world, turn.player, npc)
    if not conversation.begin():
        turn.tell(f"{world.name(npc)} is busy.")


def _only_one(turn: Turn) -> Entity | None:
    """The one person here, if there is just one."""
    people = turn.reader.npcs()
    return people[0] if len(people) == 1 else None


def _ask_which(turn: Turn, verb: str, question: str, nobody: str) -> None:
    """Ask which of the people here is meant, or say that there are none."""
    choices = [Choice(turn.world.name(e), f"{verb} #{e.id}") for e in turn.reader.npcs()]
    if choices:
        offer_choices(turn.world, turn.player, question, choices)
    else:
        turn.tell(nobody)


@command(
    "answer",
    "{number:number}",
    help="Choose a numbered reply in a conversation.",
    verbs=["reply", "choose"],
    group="People",
    details="Typing just the number works too.",
)
def answer(turn: Turn) -> None:
    world, player, number = turn.world, turn.player, turn.number("number")
    npc = partner(world, player)
    if npc is None:
        talk = player.get(Conversation)
        left = world.get(talk.partner) if talk else None
        if left:
            name = world.name(left)
            turn.tell(f"{name} has gone. You can pick it up again when you next meet.")
            return
    conversation = Talk.between(world, player, npc) if npc else None
    if conversation is None or not 1 <= number <= len(options(world, player)):
        turn.tell("That isn't one of the replies on offer.")
        return
    conversation.reply(number)


@command(
    "ask",
    "{who:npc} about {topic:words}",
    "{who:npc} for {topic:words}",
    "about {topic:words}",
    help="Ask someone about a person, place, thing or event.",
    verbs=["question", "tell me"],
    group="People",
    details="People answer from what they know, which is not always what is true. During a "
    "conversation you can leave out the name: “ask about the well”.",
)
def ask(turn: Turn) -> None:
    world, player = turn.world, turn.player
    npc = turn.entity("who") if turn.has("who") else partner(world, player)
    if npc is None:
        turn.tell("Ask whom? Try “ask someone about something”.")
        return
    topic = turn.text("topic").strip(" ?.!")
    conversation = Talk.between(world, player, npc)
    if conversation and conversation.bring_up(topic):
        return
    talk = player.get(Conversation)
    if talk and talk.partner == npc.id:
        talk.since = world.tick
    words = f"What can you tell me about {topic}?"
    world.emit(ev.Said(actor=player.id, place=player.place, listener=npc.id, words=words))
    answered = any(answer(world, player, npc, topic) for answer in world.game.first_answerers)
    if not answered and not reply_about(world, player, npc, topic):
        dialogue = script(world, npc)
        speak(world, npc, player, (dialogue.unknown if dialogue else "") or "I couldn't tell you.")
    show_options(world, player)


@command(
    "introduce",
    "",
    "{who:npc}",
    help="Find out who someone is.",
    verbs=["who are you", "what's your name", "what is your name", "what do you do"],
    group="People",
    details="In a conversation it asks whoever you are talking to.",
)
def introduce(turn: Turn) -> None:
    world, player = turn.world, turn.player
    npc = turn.entity("who") if turn.has("who") else partner(world, player) or _only_one(turn)
    if npc is None:
        _ask_which(turn, "introduce", "Who is who?", "There's nobody here to ask.")
        return
    if not reply_about(world, player, npc, "yourself"):
        person = world.person(npc)
        role = f": {person.role}" if person and person.role else ""
        turn.tell(f"{world.name(npc)}{role}.")
    show_options(world, player)


def _replies(world: World, player: Entity) -> list[str]:
    return [option.text for option in options(world, player)]


def install(game: Game) -> None:
    game.parser.replies = _replies
    for item in (talk, answer, ask, introduce):
        game.add_command(item)
