"""Memory salt: places keep what happened in them, and it can be watched again.

This is the town's only impartial witness. NPCs carry beliefs, which bend as they pass from
mouth to mouth; the salt keeps events exactly. Reading it, casting a moment into glass, and
showing the glass to someone is how a player turns a rumor back into a fact.
"""

from __future__ import annotations

from engine.api import ContentType, Event, Game
from games.long_ebb.salt.moments import Echo, Scour
from games.long_ebb.salt.reading import (
    MOMENT,
    Casting,
    HoldsCast,
    Reading,
    Recalled,
    Watched,
    cast,
    describe_glass,
    recall_,
)
from games.long_ebb.salt.traces import Salt, soak


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "echo",
            Echo,
            "echoes.yaml",
            "A past moment a room's salt still holds.",
            "room: {room}\ntitle: A quarrel\nwhen: last winter\nscene: [Two people argue.]\n",
        )
    )
    game.add_component("salt", Salt)
    game.add_component("reading", Reading)
    game.add_component("casting", Casting)
    game.add_event(Recalled)
    game.on(Event, soak)
    game.add_slot(MOMENT)
    game.add_command(recall_)
    game.add_command(cast)
    game.add_describer(describe_glass)
    game.add_condition("watched", Watched)
    game.add_condition("holds_cast", HoldsCast)
    game.add_effect("scour", Scour)
    game.add_mechanic(
        "memory_salt", "Places remember, and the memory can be read and cast in glass."
    )
