"""Getting better at things by doing them."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Entity, Event, Line, Span, View, World, link, text
from games.cairnhold.skills.definitions import GOOD, Learned, Skill, ceiling, skill_of
from games.cairnhold.vitals.fights import in_arena
from games.cairnhold.vitals.gauges import GAUGES

RISES_PER_LEVEL = 5
GROWTH = 10
"""How much a gauge grows by when someone gains a level and chooses it."""
LABELS = {gauge.name: gauge.label for gauge in GAUGES}
"""What each gauge that can grow is called."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Improved(Event):
    """Someone got better at a skill."""

    kind = "improved"
    skill: str
    level: int


def level_of(who: Entity) -> int:
    """How far someone has come, counting from 1."""
    learned = who.get(Learned)
    return 1 + (learned.rises if learned else 0) // RISES_PER_LEVEL


def needed(level: int) -> float:
    """Practice to the next point."""
    return 5 + level * 0.5


def practise(world: World, who: Entity, skill: str, amount: float) -> None:
    """Let someone get better at what they have just done. A bout in the ring teaches nothing."""
    if in_arena(world, who):
        return
    if who.kind != "player" or amount <= 0 or world.content.find(Skill, skill) is None:
        return
    learned, limit = who.need(Learned), ceiling(who, skill)
    done = learned.practice.get(skill, 0) + amount
    while (now := skill_of(who, skill)) < limit and done >= needed(now):
        done = round(done - needed(now), 3)
        learned.practice[skill] = done
        improve(world, who, skill, 1)
        if now + 1 > learned.peaks.get(skill, 0):
            learned.rises += 1
            if learned.rises % RISES_PER_LEVEL == 0:
                _grow(world, who)
        if now + 1 == GOOD == limit:
            _suggest_devotion(world, who, skill)
    learned.practice[skill] = done if skill_of(who, skill) < limit else 0


def improve(world: World, who: Entity, skill: str, by: int) -> None:
    """Make someone better at a skill, as far as they can get, and tell them."""
    learned, now = who.need(Learned), skill_of(who, skill)
    learned.skills[skill] = max(now, min(ceiling(who, skill), now + by))
    world.emit(Improved(actor=who.id, to=(who.id,), skill=skill, level=learned.skills[skill]))


def _grow(world: World, who: Entity) -> None:
    learned = who.need(Learned)
    learned.points += 1
    learned.growths += 1
    world.show(
        who,
        Line(
            "grown",
            [
                text(f"You have reached level {level_of(who)}. Choose what grows: "),
                *growth_links(),
                text(". There is a perk to choose too, under "),
                link("skills"),
                text("."),
            ],
            "notice",
        ),
    )


def _suggest_devotion(world: World, who: Entity, ref: str) -> None:
    """Say why a skill has stopped growing, and what can be done about it."""
    name = world.content.need(Skill, ref).name
    words = f"You are good at {name}, and that is as far as practice takes you. To be great at it, "
    ways = [text(words), link("devote", f"devote {name.lower()}"), text(" yourself to it.")]
    world.show(who, Line("devotion", ways, "notice"))


def growth_links() -> list[Span]:
    ways = [link(label, f"grow {name}") for name, label in LABELS.items()]
    return [ways[0], text(", "), ways[1], text(" or "), ways[2]]


def narrate(event: Improved, view: View) -> Line:
    skill = view.world.content.find(Skill, event.skill)
    name = skill.name if skill else event.skill
    return Line("improved", [text(f"{name} {event.level}.")], "quiet", event.data())
