"""Building the world from inside it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.server.building.drafting import (
    clone,
    create,
    delete,
    discard,
    edit,
    keep,
    link_rooms,
    set_,
    show,
    unset,
)
from engine.server.building.explaining import rules, types
from engine.server.building.publishing import publish, undo
from engine.server.building.reviewing import build, check, diff, find, history
from engine.server.building.trying import clock, leave, playtest, preview

if TYPE_CHECKING:
    from engine.game import Game


def install(game: Game) -> None:
    for item in (
        build, create, set_, unset, edit, show, link_rooms, clone, delete, find, check, diff,
        preview, playtest, clock, leave, publish, undo, history, discard, keep, types, rules,
    ):  # fmt: skip
        game.add_command(item)
