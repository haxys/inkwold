"""The map: where each room is drawn, and how much of it a player knows."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from typing import Any

from engine.content.contentset import ContentSet
from engine.content.definitions import COMPASS, Area, Room
from engine.world.components import Explored
from engine.world.entity import Entity
from engine.world.names import room_id
from engine.world.world import World

type Point = tuple[int, int]
FARTHEST = 60
"""How far from where it belongs a room may be drawn, if everywhere nearer is taken."""


class Grid:
    """Rooms being laid out, each on a square of its own."""

    def __init__(self, rooms: Mapping[str, Room]) -> None:
        self.rooms = rooms
        self.placed: dict[str, Point] = {ref: room.at for ref, room in rooms.items() if room.at}
        self._taken = set(self.placed.values())

    def fill(self) -> dict[str, Point]:
        """Place every room: those with a position of their own first, and what they lead to."""
        for ref in [*self.placed, *self.rooms]:
            if ref not in self.placed:
                self._put(ref, max((x for x, _ in self._taken), default=-3) + 3, 0)
            self._spread(ref)
        return self.placed

    def _put(self, ref: str, x: int, y: int) -> None:
        self.placed[ref] = self._nearest_free(x, y)
        self._taken.add(self.placed[ref])

    def _spread(self, start: str) -> None:
        """Place whatever can be walked to, in the direction that its exit says."""
        queue = deque([start])
        while queue:
            ref = queue.popleft()
            x, y = self.placed[ref]
            for way, exit in self.rooms[ref].exits.items():
                if exit.to in self.rooms and exit.to not in self.placed:
                    dx, dy = COMPASS.get(way, (0, 0))
                    self._put(exit.to, x + dx, y + dy)
                    queue.append(exit.to)

    def _nearest_free(self, x: int, y: int) -> Point:
        for radius in range(FARTHEST):
            ring = [
                (x + dx, y + dy)
                for dx in range(-radius, radius + 1)
                for dy in range(-radius, radius + 1)
                if max(abs(dx), abs(dy)) == radius and (x + dx, y + dy) not in self._taken
            ]
            if ring:
                return min(ring, key=lambda p: (abs(p[0] - x) + abs(p[1] - y), p))
        raise ValueError("the map is too crowded to lay out")


def layout(content: ContentSet) -> dict[str, Point]:
    """Grid positions for every room, following compass exits and avoiding overlaps."""
    return Grid(content.all(Room)).fill()


def map_of(world: World, player: Entity) -> dict[str, Any]:
    """Rooms the player has seen, the unexplored ways off them, and where they are."""
    points: dict[str, Point] = world.content.cached("layout", layout)
    explored = player.need(Explored).rooms
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str], None] = {}

    def node(id: str, ref: str, **known: Any) -> None:
        x, y = points[ref]
        nodes[id] = {"id": id, **known, "x": x, "y": y, "seen": id in explored}

    for id in explored:
        entity = world.get(id)
        room = world.place(entity) if entity else None
        if entity is None or room is None or entity.proto not in points:
            continue
        node(id, entity.proto, name=room.name, area=room.area)
        for exit in room.exits.values():
            target = room_id(exit.to)
            if exit.to not in points or (exit.hidden and target not in explored):
                continue
            edges[(min(id, target), max(id, target))] = None
            if target not in explored and target not in nodes:
                node(target, exit.to, name="")
    return {
        "here": world.where_id(player) or "",
        "nodes": list(nodes.values()),
        "edges": [list(edge) for edge in edges],
        "areas": {ref: area.name for ref, area in world.content.all(Area).items()},
    }
