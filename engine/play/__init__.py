"""How the world is played: commands, conversation, quests, NPC lives and narration."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from engine.game import Game


MECHANICS = {
    "movement": "Rooms joined by exits, and a map that fills in.",
    "conversation": "Talking by choosing replies, and asking about anything.",
    "quests": "Stories kept in a journal, with more than one ending.",
    "carrying": "Things take up room, and some hold others.",
    "parsing": "Plain words, with questions when they are ambiguous.",
    "routines": "People keep hours and see to their needs.",
    "regard": "People like or dislike each other, and you.",
    "reconnecting": "Everything is saved, and you return to where you were.",
}


def install(game: Game) -> None:
    """Register everything the engine itself offers on a new game."""
    from engine.play import (
        clock,
        company,
        conditions,
        effects,
        finding,
        going,
        help,
        journal,
        lives,
        looking,
        numbers,
        quests,
        social,
        stock,
        talking,
        tasks,
        things,
        triggers,
    )

    vocabulary = (conditions, effects)
    commands = (going, things, social, talking, looking, finding, help, journal)
    # Order matters for reactions: triggers set the flags that quests then look at. It matters for
    # what happens each tick too, and saved games rely on it staying as it is.
    reactions = (triggers, quests)
    systems = (clock, stock, lives, company, numbers, tasks)
    for part in (*vocabulary, *commands, *reactions, *systems):
        part.install(game)
    for name, summary in MECHANICS.items():
        game.add_mechanic(name, summary)
