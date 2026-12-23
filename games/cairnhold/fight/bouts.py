"""Bouts between people: they show what is coming as creatures do, and can lie about it.

Against a creature a swing is only a swing. In the ring each one is seen on its way, and is a cut,
something heavy, or a feint that looks heavy until it lands.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Entity, Event, Line, View, World, join, link, task_of, text
from games.cairnhold.vitals.fights import Fight

WARNING = 6
"""Seconds from the first sign of a swing to when it lands. People need time to read."""
CASTING = 3
"""Seconds a spell takes in the ring, besides its own, so that it can be seen coming too."""


@dataclass(frozen=True, slots=True)
class Move:
    """One way to swing at a person."""

    tell: str
    """What it looks like on its way. Completes 'You ...', and starts with the verb."""
    force: float = 1
    """How hard it lands beside a plain cut."""
    cost: int = 0
    """The Stamina it takes on top of a swing."""
    block: bool = True
    """Whether a raised guard stops it."""
    shove: bool = False
    """Whether a shove would put them off it."""


CUT = "cut"
HEAVY_TELL = "heave back for something heavy"
MOVES = {
    CUT: Move("draw back for a quick cut"),
    "heavy": Move(HEAVY_TELL, force=1.7, cost=5, block=False, shove=True),
    "feint": Move(HEAVY_TELL, force=0.9, cost=5),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Raised(Event):
    """Someone in the ring has begun a swing, or a spell, that will land in a few seconds."""

    kind = "raised"
    target: str
    tell: str

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


def pace(who: Entity, target: Entity) -> int:
    """Seconds added to both sides of a bout, if either has asked for more time."""
    return max(who.need(Fight).longer, target.need(Fight).longer)


def wind_up(world: World, who: Entity, target: Entity, swift: int) -> int:
    """Show a swing at somebody, and say how many ticks it will be before it lands.

    Whoever is off balance has to find their feet first, which is when to hit them.
    """
    fight = who.need(Fight)
    fight.move = fight.move or CUT
    show(world, who, target, MOVES[fight.move].tell)
    return max(4, WARNING - swift) + pace(who, target) + max(0, fight.open - world.tick)


def show(world: World, who: Entity, target: Entity, tell: str) -> None:
    world.emit(Raised(actor=who.id, target=target.id, place=who.place, tell=tell))


def aimed_at(world: World, who: Entity, target: str) -> bool:
    """Whether someone in the ring has a swing or a spell on its way to somebody."""
    task = task_of(world, who)
    return bool(
        who.kind == "player"
        and task
        and task.name in ("swing", "cast")
        and task.data.get("shown")
        and task.data.get("target") == target
    )


def answers(world: World, player: Entity) -> list[str]:
    """What to type while somebody's swing is on its way."""
    coming = any(aimed_at(world, other, player.id) for other in world.around(player))
    return ["block", "dodge", "shove"] if coming else []


def narrate(event: Raised, view: View) -> Line:
    verb, _, rest = event.tell.partition(" ")
    if not view.is_reader(event.target):
        words = f"{{actor {verb}}} {rest}, facing {{target}}."
        return view.line(event, words, "quiet", target=event.target)
    line = view.line(event, f"{{actor {verb}}} {rest}.", "warning")
    ways = join([[link("Block")], [link("dodge")], [link("shove")]], "or")
    line.spans += [text(" "), *ways, text("?")]
    line.data["urgent"] = True
    return line
