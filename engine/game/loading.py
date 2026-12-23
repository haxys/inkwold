"""Finding and importing the games that come with the engine."""

from __future__ import annotations

import importlib
from pathlib import Path

from engine.game.game import Game


def load_game(name: str) -> Game:
    """Import ``games.<name>`` and return its ``game``."""
    if not name.isidentifier():
        raise ValueError(f"{name!r} is not a game package name")
    module = importlib.import_module(f"games.{name}")
    game = getattr(module, "game", None)
    if not isinstance(game, Game):
        raise TypeError(f"games.{name} must define 'game = Game(...)'")
    return game


def installed_games(root: Path | None = None) -> list[str]:
    """The names of the games that come with the engine."""
    folder = root or Path(__file__).parents[2] / "games"
    return sorted(p.parent.name for p in folder.glob("[!_]*/__init__.py"))
