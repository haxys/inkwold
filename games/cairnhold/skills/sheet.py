"""How someone is doing, and what they could learn next."""

from __future__ import annotations

from collections.abc import Iterator

from engine.api import (
    Entity,
    Row,
    Section,
    Turn,
    World,
    command,
    link,
    most,
    number,
    show_sheet,
    strong,
    text,
)
from games.cairnhold.skills.definitions import (
    DEVOTIONS,
    GOOD,
    Learned,
    Perk,
    Skill,
    ceiling,
    skill_of,
)
from games.cairnhold.skills.growing import LABELS, RISES_PER_LEVEL, growth_links, level_of, needed


def every_skill(world: World) -> list[tuple[str, Skill]]:
    return sorted(world.content.all(Skill).items(), key=lambda s: (s[1].order, s[0]))


def perks_of(world: World, skill: str) -> list[tuple[str, Perk]]:
    found = [(ref, p) for ref, p in world.content.all(Perk).items() if p.skill == skill]
    return sorted(found, key=lambda p: (p[1].at, p[0]))


def why_not(world: World, who: Entity, ref: str) -> str:
    """Why someone can't choose a perk now, or an empty string."""
    perk, learned = world.content.need(Perk, ref), who.need(Learned)
    skill = world.content.find(Skill, perk.skill)
    if ref in learned.perks:
        return "You know it."
    if perk.after and perk.after not in learned.perks:
        before = world.content.find(Perk, perk.after)
        return f"It comes after {before.name if before else 'another'}."
    if perk.instead_of in learned.perks and perk.instead_of:
        other = world.content.find(Perk, perk.instead_of)
        return f"You chose {other.name if other else 'another'} instead."
    if skill_of(who, perk.skill) < perk.at:
        return f"It needs {skill.name if skill else 'a skill'} {perk.at}."
    return "" if learned.points else "You have no perk to spend."


def _overview(world: World, who: Entity) -> list[Section]:
    paths: dict[str, list[Row]] = {}
    for ref, skill in every_skill(world):
        ready = _ready(world, who, ref)
        more = [text(f", {ready} to choose")] if ready else []
        devoted = ", devoted" if ref in who.need(Learned).devoted else ""
        now = text(f" {skill_of(who, ref)}{devoted}")
        spans = (link(skill.name, f"skills {skill.name.lower()}"), now, *more)
        paths.setdefault(skill.path, []).append(Row("", spans, _progress(who, ref)))
    listed = [Section(path, tuple(rows)) for path, rows in paths.items()]
    return [Section("You", tuple(_you(world, who))), *listed]


def _you(world: World, who: Entity) -> Iterator[Row]:
    learned = who.need(Learned)
    towards = learned.rises % RISES_PER_LEVEL / RISES_PER_LEVEL
    yield Row("Level", (text(str(level_of(who))),), towards)
    if learned.growths:
        yield Row("Choose what grows", tuple(growth_links()))
    elif learned.points:
        yield Row("Or, for a perk, more", tuple(growth_links()))
    perks = "1 perk" if learned.points == 1 else f"{learned.points} perks"
    if learned.points and not any(_ready(world, who, ref) for ref, _ in every_skill(world)):
        perks += ". The first of each skill comes at 15, so keep at what you like doing"
    yield Row("To choose", (text(perks),))
    if any(skill_of(who, ref) >= GOOD for ref, _ in every_skill(world)):
        free = DEVOTIONS - len(learned.devoted)
        words = f"You can devote yourself to {free} more of three." if free else "All three chosen."
        yield Row("Devotion", (text(words),))
    lengths = [f"{label} {most(world, who, name):.0f}" for name, label in LABELS.items()]
    yield Row("At your best", (text(", ".join(lengths)),))
    worn = f"weapon {number(world, who, 'power'):.0f}, armour {number(world, who, 'armour'):.0f}"
    yield Row("With what you have on", (text(worn),))


def _ready(world: World, who: Entity, skill: str) -> int:
    """How many perks of a skill someone could choose now."""
    return sum(1 for perk, _ in perks_of(world, skill) if not why_not(world, who, perk))


def _progress(who: Entity, skill: str) -> float:
    """How far someone is towards the next point of a skill, from 0 to 1."""
    if skill_of(who, skill) >= ceiling(who, skill):
        return 1.0
    return min(1.0, who.need(Learned).practice.get(skill, 0) / needed(skill_of(who, skill)))


def _one(world: World, who: Entity, ref: str) -> list[Section]:
    skill, share = world.content.need(Skill, ref), _progress(who, ref)
    progress = Row("Towards the next point", (text(f"{share:.0%}"),), share)
    if skill_of(who, ref) >= ceiling(who, ref) == GOOD:
        words = "This is as good as practice makes you. To get past it, "
        way = link("devote yourself", f"devote {skill.name.lower()}")
        progress = Row("Devotion", (text(words), way, text(".")))
    return [
        Section(
            f"{skill.name} {skill_of(who, ref)}",
            (progress,),
            f"{skill.summary} It grows {skill.grows}",
        ),
        Section("Perks", tuple(_perk_row(world, who, *each) for each in perks_of(world, ref))),
        Section("", (Row("", (link("All your skills", "skills"),)),)),
    ]


def _perk_row(world: World, who: Entity, ref: str, perk: Perk) -> Row:
    if ref in who.need(Learned).perks:
        state = strong("Known.")
    elif reason := why_not(world, who, ref):
        state = text(reason)
    else:
        state = link("Choose it", f"learn {perk.name.lower()}")
    return Row(f"{perk.name}, {perk.at}", (text(f"{perk.summary} "), state))


@command(
    "skills",
    "",
    "{skill:skill}",
    help="See how you are doing, what you are good at, and what you could learn.",
    verbs=["skill", "character", "sheet", "stats", "score", "perks", "level", "level up"],
    group="Knowing",
    details="Skills grow as you use them. Every five points is a level, which lets you make "
    "Health, Stamina or Ember longer and choose a perk.",
)
def skills(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if turn.has("skill"):
        ref = turn.text("skill")
        name = world.content.need(Skill, ref).name
        again = f"skills {name.lower()}"
        show_sheet(world, player, name, _one(world, player, ref), again)
    else:
        show_sheet(world, player, world.name(player), _overview(world, player), "skills")
