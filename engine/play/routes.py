"""The shortest way from one room to another."""

from __future__ import annotations

from collections import deque

from engine.content.contentset import ContentSet
from engine.content.definitions import Exit, Room
from engine.content.rules import passes
from engine.world.entity import Entity
from engine.world.names import room_id
from engine.world.world import World

type Way = tuple[str, str]
"""A room's id, and the name of an exit from it."""


class Routes:
    """How every room leads to every other, for one set of content.

    The ways to a room are worked out when somebody first wants to go there, and then kept. They
    are kept apart for each set of exits that are hidden at the time, of which there are few.
    """

    def __init__(self, content: ContentSet) -> None:
        self._into: dict[str, list[Way]] = {}
        """Room to each way that leads into it."""
        self.hideable: dict[Way, Exit] = {}
        """The exits that aren't always there."""
        self._towards: dict[tuple[str, frozenset[Way]], dict[str, str]] = {}
        for ref, room in content.all(Room).items():
            for way, exit in room.exits.items():
                if content.find(Room, exit.to):
                    self._into.setdefault(room_id(exit.to), []).append((room_id(ref), way))
                    if exit.hidden:
                        self.hideable[room_id(ref), way] = exit

    def way(self, origin: str, goal: str, hidden: frozenset[Way] = frozenset()) -> str | None:
        """The exit that begins the shortest path that uses none of those hidden."""
        key = (goal, hidden)
        if key not in self._towards:
            self._towards[key] = self._spread(goal, hidden)
        return self._towards[key].get(origin)

    def _spread(self, goal: str, hidden: frozenset[Way]) -> dict[str, str]:
        towards: dict[str, str] = {}
        queue, seen = deque([goal]), {goal}
        while queue:
            for room, way in self._into.get(queue.popleft(), ()):
                if room not in seen and (room, way) not in hidden:
                    seen.add(room)
                    towards[room] = way
                    queue.append(room)
        return towards


def next_way(world: World, origin: str, goal: str, who: Entity | None = None) -> str | None:
    """The exit that begins the shortest path for someone, ignoring closed doors.

    It never leads through an exit that is hidden from them.
    """
    routes: Routes = world.content.cached("routes", Routes)
    hidden = frozenset(
        way
        for way, exit in routes.hideable.items()
        if passes(exit.hidden, world.context(who, world.get(way[0])))
    )
    return routes.way(origin, goal, hidden)
