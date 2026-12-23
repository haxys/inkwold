"""What skills, perks and levels add to someone's numbers."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Entity, World
from games.cairnhold.skills.definitions import START, Learned, Perk, Skill
from games.cairnhold.skills.growing import GROWTH


@dataclass(frozen=True, slots=True)
class _Index:
    """What gives each number, so that asking for one looks at little."""

    skills: dict[str, list[tuple[str, float]]]
    perks: dict[str, list[tuple[str, float]]]


def _index(world: World) -> _Index:
    def build(content: object) -> _Index:
        skills: dict[str, list[tuple[str, float]]] = {}
        perks: dict[str, list[tuple[str, float]]] = {}
        for ref, skill in world.content.all(Skill).items():
            for name, by in skill.each.items():
                skills.setdefault(name, []).append((ref, by))
        for ref, perk in world.content.all(Perk).items():
            for name, by in perk.lends.items():
                perks.setdefault(name, []).append((ref, by))
        return _Index(skills, perks)

    return world.content.cached("skill_numbers", build)


def lent(world: World, who: Entity, name: str) -> float:
    learned = who.get(Learned)
    if learned is None:
        return 0
    index = _index(world)
    total: float = learned.grown.get(name, 0) * GROWTH
    for skill, by in index.skills.get(name, ()):
        total += (learned.skills.get(skill, START) - START) * by
    for perk, by in index.perks.get(name, ()):
        total += by if perk in learned.perks else 0
    return total
