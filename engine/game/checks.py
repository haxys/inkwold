"""Where the Python half and the content half of a game do not fit together."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.contentset import ContentSet
from engine.content.definitions import Help, Room
from engine.content.problems import Problem
from engine.text import near_miss

if TYPE_CHECKING:
    from engine.game.game import Game


def first_room(game: Game, content: ContentSet) -> list[Problem]:
    start = game.settings.start_room
    if content.find(Room, start):
        return []
    hint = near_miss(start, content.all(Room))
    return [Problem(f"{game.name} → start_room", f"there is no room called {start!r}{hint}")]


def level_panel(game: Game) -> list[Problem]:
    """The panel that a theme draws as a level has to be there."""
    level = game.settings.theme.get("level", "").partition("/")[0]
    if not level or level in game.panels:
        return []
    message = f"there is no panel called {level!r}{near_miss(level, game.panels)}"
    return [Problem(f"{game.name} → theme.level", message)]


def unexplained(game: Game, content: ContentSet) -> list[Problem]:
    explained = {name for topic in content.all(Help).values() for name in topic.mechanics}
    return [
        Problem(
            f"{game.name} → mechanics",
            f"no help topic explains {name!r}; add one with 'mechanics: [{name}]'",
        )
        for name in game.mechanics
        if name not in explained
    ]


def unknown_mechanics(game: Game, content: ContentSet) -> list[Problem]:
    return [
        Problem(
            f"help {id} → mechanics",
            f"there is no mechanic called {name!r}{near_miss(name, game.mechanics)}",
        )
        for id, topic in content.all(Help).items()
        for name in topic.mechanics
        if name not in game.mechanics
    ]
