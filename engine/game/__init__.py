"""A game: everything one package plugs into the engine."""

from engine.game.extensions import Caution, Guard, Mechanic, Money
from engine.game.game import Game
from engine.game.loading import installed_games, load_game
from engine.game.settings import Settings

__all__ = [
    "Caution",
    "Game",
    "Guard",
    "Mechanic",
    "Money",
    "Settings",
    "installed_games",
    "load_game",
]
