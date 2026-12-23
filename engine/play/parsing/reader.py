"""What one player can see, reach and do where they are."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from engine.content.definitions import Action, Item, Npc, Room
from engine.content.rules import passes
from engine.content.types import read
from engine.world.components import Explored
from engine.world.entity import Entity
from engine.world.world import World


@dataclass(frozen=True, slots=True)
class Detail:
    """Scenery named in a room's description."""

    name: str
    """What it goes by, and other words for it, with commas between them."""
    text: str

    @property
    def names(self) -> tuple[str, ...]:
        """Each thing it goes by."""
        return tuple(name.strip() for name in self.name.split(","))


@dataclass(slots=True)
class Reader:
    """The parser's view: one player in one world."""

    world: World
    player: Entity

    @property
    def here(self) -> Entity:
        """The room the player is in."""
        return self.world.here(self.player)

    def held(self) -> list[Entity]:
        """What the player carries, and then what they have on, so that a spare comes first."""
        return sorted(self.world.items(self.player.id), key=lambda e: self.world.is_worn(e))

    def loose(self) -> list[Entity]:
        """Visible items lying in the room itself."""
        return [i for i in self.world.items(self.here.id) if self._seen(i)]

    def lying(self) -> list[Entity]:
        """Visible items in the room, including inside open containers there or in hand."""
        return [*self.loose(), *self.contained()]

    def contained(self) -> list[Entity]:
        """What is in open containers here or in hand."""
        return self._in([*self.world.items(self.here.id), *self.held()])

    def carried(self) -> list[Entity]:
        """What the player carries, and what is in their bags."""
        return [*self.held(), *self._in(self.held())]

    def _in(self, holders: Sequence[Entity]) -> list[Entity]:
        return [
            inner
            for holder in holders
            if self.world.is_container(holder) and self._seen(holder)
            for inner in self.world.items(holder.id)
        ]

    def people(self) -> list[Entity]:
        """Characters here whom the player can see."""
        return [
            e for e in self.world.characters(self.here.id) if e is not self.player and self._seen(e)
        ]

    def npcs(self) -> list[Entity]:
        """Characters here who are not players."""
        return [e for e in self.people() if e.kind == "npc"]

    def reachable(self) -> list[Entity]:
        """Everything the player could name: held, here, and in containers."""
        return [*self.held(), *self.people(), *self.lying()]

    def _seen(self, entity: Entity) -> bool:
        return self.world.can_see(self.player, entity)

    def ways(self) -> dict[str, str]:
        """Visible exits: way to room ref."""
        room = self.world.place(self.here)
        if room is None:
            return {}
        ctx = self.world.context(self.player, self.here)
        return {
            way: exit.to
            for way, exit in room.exits.items()
            if self.world.room(exit.to) and not (exit.hidden and passes(exit.hidden, ctx))
        }

    def details(self) -> list[Detail]:
        """Scenery worth looking at here."""
        room = self.world.place(self.here)
        if room is None:
            return []
        ctx = self.world.context(self.player, self.here)
        seen = ((names, read(prose, ctx)) for names, prose in room.details.items())
        return [Detail(names, body) for names, body in seen if body]

    def explored(self) -> list[Entity]:
        """Rooms the player has been in, and that are still there."""
        rooms = (self.world.get(id) for id in self.player.need(Explored).rooms)
        return [room for room in rooms if room]

    def actions(self) -> Iterator[tuple[Entity, str, Action]]:
        """Authored verbs on offer here: ``(owner, verb, action)``."""
        for owner in [self.here, *self.reachable()]:
            definition = self.world.definition(owner)
            if isinstance(definition, (Room, Item, Npc)):
                for verb, action in definition.actions.items():
                    if passes(action.show, self.world.context(self.player, owner)):
                        yield owner, verb, action
