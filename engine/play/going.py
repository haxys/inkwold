"""Commands for getting about."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.movement import end_talk, step
from engine.play.parsing.commands import Turn, command
from engine.play.routes import next_way
from engine.play.tasks import interrupt
from engine.play.trips import set_out, stride, walk
from engine.world.components import Conversation, Explored, Following, Trip
from engine.world.entity import Entity
from engine.world.events import Halted, Moved
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def _choose_own_way(player: Entity) -> None:
    """Going somewhere by hand puts an end to a longer walk, and to following anyone."""
    player.drop(Trip)
    player.drop(Following)


@command(
    "go",
    "{way:exit}",
    help="Move through an exit.",
    verbs=["walk", "head", "run", "enter", "climb", "leave", "leave by", "go to the", "exit",
           "go through", "go out", "go out by", "go in", "go into", "get off", "get on", "get in",
           "get out", "get out by", "get down", "get up", "climb onto", "step", "jump"],
    group="Moving",
    details="You can also type the direction on its own, or a short form such as “n” or “sw”. "
    "Naming the place an exit leads to works too.",
    examples=["go north", "n"],
)  # fmt: skip
def go(turn: Turn) -> None:
    _choose_own_way(turn.player)
    turn.warn(step(turn.world, turn.player, turn.text("way")))


@command(
    "back",
    help="Return to the room you just came from.",
    verbs=["go back", "turn back", "head back", "walk back", "return"],
    group="Moving",
)
def back(turn: Turn) -> None:
    world, player = turn.world, turn.player
    last = player.need(Explored).came_from
    if last not in world.entities:
        turn.tell("You've come from nowhere in particular.")
        return
    way = next_way(world, turn.here.id, last, turn.player)
    _choose_own_way(player)
    turn.warn(step(world, player, way) if way else "There's no way back from here.")


@command(
    "follow",
    "{who:character}",
    help="Go wherever someone goes.",
    verbs=["go with", "walk with", "come with"],
    group="Moving",
    details="You keep up until you “stop”, go somewhere yourself, or cannot get through.",
)
def follow(turn: Turn) -> None:
    who = turn.entity("who")
    turn.player.drop(Trip)
    turn.player.need(Following).leader = who.id
    turn.tell(f"You follow {turn.world.name(who)}. Type “stop” to stop.")


def _keep_up(world: World, event: Moved) -> None:
    for person in world.characters(event.origin or ""):
        following = person.get(Following)
        if following is None or following.leader != event.actor:
            continue
        reason = step(world, person, event.way) if event.way else "They are gone."
        if reason:
            person.drop(Following)
            world.tell(person, f"You stop following. {reason}", "quiet")


@command(
    "travel",
    "{place:place}",
    "to {place:place}",
    help="Walk to a place you have already been, one room at a time.",
    verbs=["go to", "walk to", "return to", "head to", "go back to"],
    group="Moving",
    details="You pass through every room on the way, so you may meet people or be stopped. "
    "Places you know are only named as you go by. "
    "Type anything else that moves you to change course, or “stop”. You stop by yourself before "
    "a step that looks unwise.",
    examples=["travel to {place}"],
)
def travel(turn: Turn) -> None:
    goal = turn.entity("place")
    if goal.id == turn.here.id:
        turn.tell("You're already there.")
        return
    turn.player.drop(Following)
    way = next_way(turn.world, turn.here.id, goal.id, turn.player)
    if way is None:
        turn.tell("You can't think of a way to walk there from here.", "warning")
        return
    end_talk(turn.player)
    turn.tell(f"You set off for {turn.world.name(goal)}.", "quiet")
    set_out(turn.world, turn.player, goal.id, "")
    reason = stride(turn.world, turn.player, way)
    turn.warn(reason)
    if reason or turn.player.place == goal.id:
        turn.player.need(Trip).goal = ""


@command(
    "stop",
    help="Stop walking, or end a conversation.",
    verbs=["halt", "wait", "stop following", "bye", "goodbye"],
    group="Moving",
)
def stop(turn: Turn) -> None:
    trip = turn.player.get(Trip)
    talking = turn.player.get(Conversation)
    following = turn.player.drop(Following)
    if interrupt(turn.world, turn.player):
        turn.tell("You stop what you are doing.", "quiet")
    elif trip and trip.goal:
        trip.goal = ""
        turn.tell("You stop.")
        turn.world.emit(Halted(actor=turn.player.id, to=(turn.player.id,), place=turn.here.id))
    elif following:
        turn.tell("You stop following.")
    elif talking:
        end_talk(turn.player)
        turn.tell("You let the conversation rest.")
    elif "bye" in turn.raw.lower():
        turn.tell("Nobody is talking to you just now. To leave the game, type “quit”.")
    else:
        turn.tell("You take a moment.", "quiet")


def install(game: Game) -> None:
    for item in (go, back, follow, travel, stop):
        game.add_command(item)
    game.add_system("walking", walk)
    game.on(Moved, _keep_up)
