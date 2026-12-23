"""Being held: what makes some fights too much for one person.

A blow can take hold of whoever it lands on. They can neither fight nor walk until it lets go,
they work themselves loose, or a friend gets them out, which is much the quickest.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from engine.api import (
    Entity,
    Event,
    Game,
    Line,
    Refused,
    Turn,
    View,
    World,
    begin_task,
    command,
    interrupt,
    level,
    link,
    shift,
    task_of,
    text,
)
from games.cairnhold.fight.blows import set_upon
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.vitals.fights import Fight, Held, fighting, holder_of
from games.cairnhold.vitals.gauges import STAMINA

PULL, FREE = 2, 2
"""Seconds that a struggle takes, and getting a friend out."""
LOOSENS, EFFORT = 3, 6
"""How many seconds a struggle takes off being held, and the Stamina it costs."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Seized(Event):
    """A creature has hold of someone."""

    kind = "seized"
    target: str

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Freed(Event):
    """Someone got a friend loose, or themselves if ``target`` is the actor."""

    kind = "freed"
    target: str

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


def seize(world: World, who: Entity, by: Entity, seconds: int, crush: int = 0) -> None:
    """Have a creature take hold of someone, who has to stop whatever they were doing."""
    interrupt(world, who)
    who.need(Fight).guard = ""
    who.put(Held(by=by.id, until=world.tick + seconds, crush=crush))
    world.emit(Seized(actor=by.id, target=who.id, place=who.place))


def _loose(world: World, who: Entity, by: Entity) -> None:
    """Let go of someone, who goes back to fighting what had them."""
    holder = holder_of(world, who)
    who.drop(Held)
    world.emit(Freed(actor=by.id, target=who.id, place=who.place))
    if holder:
        set_upon(world, who, holder)


@command(
    "free",
    "",
    "{who:character}",
    help="Get a friend loose from whatever has hold of them.",
    verbs=["rescue", "cut loose", "pull free", "help"],
    group="Fighting",
    details="It takes two seconds, and you go back to fighting afterwards.",
)
def free(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if holder_of(world, player):
        raise Refused("You need getting out yourself. “Struggle”.")
    near = [e for e in world.around(player) if e is not player and holder_of(world, e)]
    friend = turn.entity("who") if turn.has("who") else next(iter(near), None)
    if friend is None:
        raise Refused("Nobody here is held.")
    if friend not in near:
        raise Refused(f"Nothing has hold of {world.name(friend)}.")
    player.need(Fight).guard = ""
    begin_task(
        world, player, "free", FREE, {"target": friend.id}, f"getting {world.name(friend)} loose"
    )
    turn.tell(f"You get your hands to whatever has {world.name(friend)}.", "action")


def _finish_freeing(world: World, who: Entity, data: dict[str, Any]) -> None:
    friend = world.get(str(data["target"]))
    if friend is None or friend.place != who.place:
        return
    holder = holder_of(world, friend)
    if holder:
        _loose(world, friend, who)
        set_upon(world, who, holder)


@command(
    "struggle",
    help="Try to work yourself loose from something that has hold of you.",
    verbs=["break free", "wriggle", "get loose", "pull away"],
    group="Fighting",
    details="Each try takes two seconds and some Stamina. A friend can do it at once, with “free”.",
)
def struggle(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if not holder_of(world, player):
        raise Refused("Nothing has hold of you.")
    task = task_of(world, player)
    if task and task.name == "struggle":
        turn.tell("You are pulling as hard as you can.", "quiet")
        return
    if level(world, player, STAMINA) < EFFORT:
        raise Refused("You haven't the breath for it. Give it a moment.")
    shift(world, player, STAMINA, -EFFORT)
    begin_task(world, player, "struggle", PULL, doing="trying to get loose")
    turn.tell("You pull against it.", "action")


def _pull(world: World, who: Entity, data: dict[str, Any]) -> None:
    held = who.get(Held)
    if held is None or not holder_of(world, who):
        return
    held.until -= LOOSENS
    if held.until <= world.tick:
        _loose(world, who, who)
    else:
        world.tell(who, f"It gives a little. About {held.until - world.tick} seconds left.")


def _slacken(world: World) -> None:
    """Crush whoever is held, and let go of them if their time is up or their captor is gone."""
    for who in world.players():
        holder, held = holder_of(world, who), who.get(Held)
        if holder and held and held.crush:
            hurt(world, who, held.crush, holder)
        if who.has(Held) and not holder_of(world, who):
            who.drop(Held)
            if fighting(world, who):
                world.emit(Freed(actor=who.id, target=who.id, place=who.place))


def _stay(world: World, who: Entity, thing: Entity | None, way: str) -> str | None:
    if holder := holder_of(world, who):
        return f"The {world.name(holder)} has hold of you. “Struggle” to get loose."
    return None


def _look(world: World, viewer: Entity, who: Entity) -> str:
    if holder := holder_of(world, who):
        return f"The {world.name(holder)} has hold of {'you' if viewer is who else 'them'}."
    return ""


def _urgent(world: World, player: Entity) -> list[str]:
    """What to type when someone is held: struggle, or get them out."""
    if holder_of(world, player):
        return ["struggle"]
    near = world.around(player)
    return [f"free {world.name(e)}" for e in near if e is not player and holder_of(world, e)]


def _seized(event: Seized, view: View) -> Line:
    if view.is_reader(event.target):
        words = "{actor} has hold of you, and it hurts. You can't fight or walk."
        line = view.line(event, words, "warning")
        line.spans += [text(" "), link("Struggle", "struggle"), text(", or shout for a friend.")]
        line.data["urgent"] = True
        return line
    line = view.line(event, "{actor} has hold of {target}.", "warning", target=event.target)
    friend = view.world.get(event.target)
    if friend:
        name = view.world.name(friend)
        line.spans += [text(" "), link(f"Free {name}", f"free {name}"), text("?")]
    return line


def _freed(event: Freed, view: View) -> Line:
    if event.actor == event.target:
        return view.line(event, "{actor get} loose.", "action")
    return view.line(event, "{actor get} {target} loose.", "action", target=event.target)


def install(game: Game) -> None:
    game.add_component("held", Held)
    game.add_event(Seized, _seized)
    game.add_event(Freed, _freed)
    game.add_command(free)
    game.add_command(struggle)
    game.add_task("free", _finish_freeing)
    game.add_task("struggle", _pull)
    game.add_system("holding", _slacken)
    game.add_guard("move", _stay)
    game.add_describer(_look)
    game.add_urgent(_urgent)
    game.add_mechanic("great", "Some creatures take several people, who have to help each other.")
