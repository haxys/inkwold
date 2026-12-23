"""What a town that is short of food feels."""

from __future__ import annotations

from engine.api import Drives, Hour, World

HUNGRY_AT = 96


def starve(world: World, event: Hour) -> None:
    """Mark those whose hunger has gone unanswered. It changes how they vote and talk."""
    for npc in world.of_kind("npc"):
        drives = npc.get(Drives)
        if drives and "hunger" in drives.levels:
            world.set_var(npc, "hungry", drives.levels["hunger"] >= HUNGRY_AT)
