"""Choosing perks, and what grows."""

from __future__ import annotations

from engine.api import Reader, Refused, Turn, command, listing, most
from games.cairnhold.skills.definitions import DEVOTIONS, GOOD, Learned, Perk, Skill, skill_of
from games.cairnhold.skills.growing import LABELS
from games.cairnhold.skills.sheet import every_skill, why_not


@command(
    "learn",
    "{perk:perk}",
    help="Choose a perk, with a point from gaining a level.",
    verbs=["choose perk", "take perk"],
    group="Knowing",
)
def learn(turn: Turn) -> None:
    world, player, ref = turn.world, turn.player, turn.text("perk")
    if reason := why_not(world, player, ref):
        raise Refused(reason)
    perk, learned = world.content.need(Perk, ref), player.need(Learned)
    learned.points -= 1
    learned.perks.append(ref)
    turn.tell(f"You have learned {perk.name}. {perk.summary}", "notice")


@command(
    "grow",
    "{gauge:gauge}",
    help="Make your Health, Stamina or Ember longer, after gaining a level.",
    details="Each level lets you do it once. A perk you have no use for can go on it too.",
    verbs=["raise"],
    group="Knowing",
)
def grow(turn: Turn) -> None:
    learned, gauge = turn.player.need(Learned), turn.text("gauge")
    if learned.growths:
        learned.growths -= 1
    elif learned.points:
        learned.points -= 1
        turn.tell("That was a perk you had to spend.", "quiet")
    else:
        raise Refused("That comes with your next level.")
    learned.grown[gauge] = learned.grown.get(gauge, 0) + 1
    full = most(turn.world, turn.player, gauge)
    turn.tell(f"Your {LABELS[gauge]} can now reach {full:.0f}.", "notice")


def devoted_names(turn: Turn) -> str:
    refs = turn.player.need(Learned).devoted
    return listing([turn.world.content.need(Skill, ref).name for ref in refs])


@command(
    "devote",
    "{skill:skill}",
    help="Give yourself to a skill, so that you can get past 40 in it.",
    verbs=["devote to", "devote myself to", "specialise in", "specialize in"],
    group="Knowing",
    details="You can be good at everything, and great at three things. “Turn from” gives one up.",
)
def devote(turn: Turn) -> None:
    ref, learned = turn.text("skill"), turn.player.need(Learned)
    name = turn.world.content.need(Skill, ref).name
    if ref in learned.devoted:
        raise Refused(f"You already are devoted to {name}.")
    if skill_of(turn.player, ref) < GOOD:
        raise Refused(f"Get to {GOOD} in {name} first. By then you will know if you want to.")
    if len(learned.devoted) >= DEVOTIONS:
        raise Refused(
            f"You are devoted to {devoted_names(turn)}, and nobody has room for more. "
            "“Turn from” one of them first."
        )
    learned.devoted.append(ref)
    left = DEVOTIONS - len(learned.devoted)
    more = f"You can choose {left} more." if left else "That is all three."
    turn.tell(f"You are devoted to {name}. There is no limit to how good you can get. {more}")


@command(
    "turn from",
    "{skill:skill} {sure:words}",
    "{skill:skill}",
    help="Stop being devoted to a skill, to make room for another.",
    verbs=["forsake"],
    group="Knowing",
    details="You fall back to 40 in it, and get back what you spent on perks above that.",
)
def turn_from(turn: Turn) -> None:
    world, ref, learned = turn.world, turn.text("skill"), turn.player.need(Learned)
    name = world.content.need(Skill, ref).name
    if ref not in learned.devoted:
        raise Refused(f"You aren't devoted to {name}.")
    if not turn.has("sure") or turn.text("sure").strip(" .!").casefold() != "for good":
        raise Refused(
            f"You would fall back to {GOOD} in {name}, and lose its perks above that. You would "
            f"get their points back. To go ahead, type “turn from {name.lower()} for good”."
        )
    now = skill_of(turn.player, ref)
    learned.devoted.remove(ref)
    learned.peaks[ref] = max(now, learned.peaks.get(ref, 0))
    learned.skills[ref] = min(now, GOOD)
    learned.practice[ref] = 0
    lost = [p for p in learned.perks if _beyond(world.content.find(Perk, p), ref)]
    learned.perks = [p for p in learned.perks if p not in lost]
    learned.points += len(lost)
    turn.tell(f"You turn away from {name}. You have {len(lost)} perks back to choose again.")


def _beyond(perk: Perk | None, skill: str) -> bool:
    """Whether a perk belongs to a skill, and takes more than being good at it."""
    return perk is not None and perk.skill == skill and perk.at > GOOD


def skill_choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {ref: (skill.name,) for ref, skill in every_skill(reader.world)}


def perk_choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {ref: (perk.name,) for ref, perk in reader.world.content.all(Perk).items()}
