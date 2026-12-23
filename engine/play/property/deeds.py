"""Property as it is written, and who holds it."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.definitions import Item
from engine.content.problems import Fault
from engine.content.types import ContentType, Definition, ItemRef, RoomRef
from engine.play.groups.roll import group_of
from engine.world.entity import Component, Entity
from engine.world.world import World

DAY = 1440
AHEAD = 4
"""How many terms can be paid for in advance, the one that is running among them."""


class Property(Definition):
    """Somewhere, or something, that one player at a time can have for their own."""

    name: str
    """What it is called: 'The Loft'."""
    at: RoomRef
    """Where someone stands to take it, and where they end up when they lose it."""
    rooms: tuple[RoomRef, ...] = ()
    """The rooms that nobody else may walk into."""
    chest: ItemRef | None = Field(
        default=None, description="A container that nobody else may take things from."
    )
    summary: str = ""
    """A line about it, for someone wondering whether to take it."""
    price: int = Field(ge=0)
    """What it costs, for each term or for good."""
    days: int = Field(
        default=0, ge=0, description="How many of the world's days a term is. 0 is for good."
    )
    holds: int = Field(default=40, ge=1, le=500)
    """How many things can be kept in it."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        if not self.rooms and not self.chest:
            yield (), "a property needs 'rooms', a 'chest' or both"
        if self.at in self.rooms:
            yield ("at",), "stand outside to take it, not in one of its own rooms"
        chest = content.find(Item, self.chest)
        if chest and not (chest.container and chest.fixed):
            yield ("chest",), "it has to be a container, and fixed so that it can't be carried off"


PROPERTY = ContentType(
    "property",
    Property,
    "properties.yaml",
    "A room, a chest or a stall that a player can have for their own.",
    "name: The Loft\nat: {room}\nrooms: []\nprice: 10\ndays: 30\n",
)


@dataclass(slots=True)
class Deed:
    """Who has a property."""

    owner: str
    until: int = 0
    """The tick it is paid up to, or 0 if it is theirs for good."""
    guests: list[str] = field(default_factory=list)
    """The ids of the players who may come and go as the owner does."""
    shared: str = ""
    """A kind of group. Everyone who is in the same one as the owner is a guest."""
    warned: bool = False


@dataclass(slots=True)
class Deeds(Component):
    """Every property that somebody has."""

    held: dict[str, Deed] = field(default_factory=dict)
    """Property id to its deed."""


def deeds(world: World) -> dict[str, Deed]:
    """Who has what, by the id of the property."""
    return world.part(Deeds).held


def properties(world: World) -> Mapping[str, Property]:
    return world.content.all(Property)


def held_by(world: World, who: Entity) -> dict[str, Deed]:
    """The properties that are someone's own."""
    known = properties(world)
    return {id: d for id, d in deeds(world).items() if d.owner == who.id and id in known}


def is_let_in(world: World, deed: Deed | None, who: Entity) -> bool:
    """Whether someone is the owner of a property or a guest there."""
    if deed is None:
        return False
    if who.id == deed.owner or who.id in deed.guests:
        return True
    owner = world.get(deed.owner)
    group = group_of(world, owner, deed.shared) if owner and deed.shared else None
    return group is not None and who.id in group.ranks


def property_of(world: World, place: Entity | None) -> tuple[str, Property] | None:
    """What a room or a container belongs to, if it can be anyone's."""
    if place is None or place.kind not in ("room", "item"):
        return None
    for id, each in properties(world).items():
        if (place.proto in each.rooms) if place.kind == "room" else (place.proto == each.chest):
            return id, each
    return None


def places_of(world: World, held: Property) -> list[Entity]:
    """The rooms of a property, and its chest."""
    rooms = [room for ref in held.rooms if (room := world.room(ref))]
    chests = [item for item in world.of_kind("item") if item.proto == held.chest]
    return rooms + chests if held.chest else rooms


def belongings(world: World, held: Property) -> list[Entity]:
    """What people have left in a property. What it comes with isn't counted."""
    found: list[Entity] = []
    for place in places_of(world, held):
        room = world.place(place)
        own = {stock.item for stock in room.stock} if room else set[str]()
        for item in world.items(place.id):
            kind = world.item(item)
            if kind and not kind.fixed and item.proto not in own and item.proto != held.chest:
                found.append(item)
    return found


def days_left(world: World, deed: Deed) -> int:
    """How many of the world's days are still paid for, counting one that has begun."""
    return max(0, -(-(deed.until - world.tick) // world.ticks(DAY)))
