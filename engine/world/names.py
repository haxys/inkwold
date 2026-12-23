"""The ids of live things that there is only ever one of."""

from __future__ import annotations


def room_id(ref: str) -> str:
    """The entity id of the room with this content id."""
    return f"room/{ref}"


def npc_id(ref: str) -> str:
    """The entity id of the NPC with this content id."""
    return f"npc/{ref}"


def player_id(name: str) -> str:
    """The entity id of the player with this name."""
    return f"player/{name.casefold()}"
