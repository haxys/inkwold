"""Skills grow by being used, and perks change what they let you do.

A skill or a perk does nothing by itself. Each adds to the numbers that fighting, casting and
making things already ask about, so a new perk is a few lines of content.
"""

from __future__ import annotations

from engine.api import ContentType, Game, choice_slot
from games.cairnhold.skills.choosing import (
    devote,
    grow,
    learn,
    perk_choices,
    skill_choices,
    turn_from,
)
from games.cairnhold.skills.definitions import Learned, Perk, Skill
from games.cairnhold.skills.growing import LABELS, Improved, narrate
from games.cairnhold.skills.numbers import lent
from games.cairnhold.skills.rules import KnowsPerk, Practise, SkillIs, Teach, Train
from games.cairnhold.skills.sheet import skills


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "skill",
            Skill,
            "skills.yaml",
            "Something people get better at by doing it.",
            "name: Fishing\npath: Living\nsummary: Catching supper.\ngrows: as you fish.\n",
            shared=True,
        )
    )
    game.add_content_type(
        ContentType(
            "perk",
            Perk,
            "perks.yaml",
            "Something to learn once a skill is good enough.",
            "name: Patience\nskill: {skill}\nat: 15\nsummary: You can wait longer.\n",
            shared=True,
        )
    )
    game.add_component("learned", Learned)
    game.add_event(Improved, narrate)
    game.add_lender(lent)
    game.add_slot(
        choice_slot("skill", "a skill", skill_choices, "“{}” isn't a skill. See “skills”.")
    )
    game.add_slot(choice_slot("perk", "a perk", perk_choices, "There's no perk called “{}”."))
    game.add_slot(
        choice_slot(
            "gauge",
            "Health, Stamina or Ember",
            lambda reader: {name: (label,) for name, label in LABELS.items()},
            "Choose Health, Stamina or Ember.",
        )
    )
    for each in (skills, learn, grow, devote, turn_from):
        game.add_command(each)
    game.add_shortcut("Skills", "skills")
    game.add_condition("skill", SkillIs)
    game.add_condition("perk", KnowsPerk)
    game.add_effect("train", Train)
    game.add_effect("practise", Practise)
    game.add_effect("teach", Teach)
    game.add_mechanic("skills", "Skills grow with use. Levels bring longer gauges and perks.")
    game.add_mechanic("devotion", "Anyone can be good at everything, and great at three things.")
