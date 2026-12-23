"""Bringing a world back as it was when the server stopped."""

from __future__ import annotations

import logging

from engine.content.contentset import Change, ContentSet
from engine.game import Game
from engine.inputs import Leave, Publish
from engine.server.library import Library
from engine.simulation import Simulation
from engine.store import Store

log = logging.getLogger("inkwold.host")


def wake(game: Game, store: Store, library: Library, seed: int) -> Simulation:
    """Restore the last checkpoint, replay what happened after it, then read the disk.

    The journal is replayed on the content it was typed against. Edits made while the server was
    down come after it, as a publication, and a file that is broken now keeps its last good
    version.
    """
    snapshot, journal = store.load_world()
    known = _saved_content(game, store)
    content = library.read(known)
    if homeless := game.first_room_fault(content):
        raise ValueError(str(homeless[0]))
    if snapshot is None:
        return Simulation(game, content, seed)
    simulation = Simulation.restore(game, known or content, snapshot)
    world = simulation.world
    for item in journal:
        simulation.apply(item)
    for player in world.players():
        simulation.apply(Leave(player=player.id))
    if changes := world.content.differences(content):
        simulation.apply(Publish.of(changes))
    world.content = world.content.located(content)
    log.info("world restored", extra={"tick": world.tick, "replayed": len(journal)})
    return simulation


def _saved_content(game: Game, store: Store) -> ContentSet | None:
    """The definitions the world was running on at the last checkpoint."""
    saved = store.load_content()
    if saved is None:
        return None
    return ContentSet(game.types, game.rules).patched(Change(*entry) for entry in saved)[0]
