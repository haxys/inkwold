"""The Long Ebb: a town on a seabed the sea left forty years ago, and is coming back for."""

from __future__ import annotations

from pathlib import Path

from engine.api import Entity, Game, Settings, World
from games.long_ebb import compact, deeds, rumor, salt, senses, tide, trade
from games.long_ebb.trade.purse import pay

STARTING_TALLIES = 12


def _welcome(world: World, player: Entity) -> None:
    pay(player, STARTING_TALLIES)


def _keep_keepsakes(world: World, _giver: Entity, item: Entity | None, to: str) -> str | None:
    """Things a story turns on stay with the player, except where the story takes them."""
    definition = world.item(item) if item else None
    receiver = world.get(to)
    if (
        item
        and definition
        and receiver
        and receiver.kind == "npc"
        and "keepsake" in definition.tags
    ):
        name = world.name(receiver)
        return f"{name} has no use for the {world.name(item)}, and says so. You keep it."
    return None


def build(content: Path, start_room: str = "landing.tailgate") -> Game:
    """Assemble the game's mechanics over a folder of content."""
    made = Game(
        "long_ebb",
        "The Long Ebb",
        content,
        Settings(
            start_room=start_room,
            tagline="The sea left forty years ago. It is coming back.",
            welcome=(
                "Forty years ago the tide went out and did not return. People moved down onto "
                "the bare seabed and built a town there. You are the newest of them."
            ),
            opening_minute=8 * 60,
            capacity_unit="lb",
            theme={"motif": "water", "level": "tide"},
        ),
    )
    # Order matters: answers are tried in the order added, and goods and law are more exact
    # than hearsay.
    for part in (senses, deeds, tide, compact, trade, salt, rumor):
        part.install(made)
    made.on_newcomer(_welcome)
    made.add_guard("give", _keep_keepsakes)
    return made


game = build(Path(__file__).parent / "content")
