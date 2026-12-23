"""The running world: live entities, a clock, a seeded generator, and an event queue.

The world does no I/O and never reads the real time. Given the same starting state and the
same inputs it always reaches the same state, which is what makes sessions replayable.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from engine.content.contentset import ContentSet
from engine.content.definitions import Item, Npc, Room
from engine.content.rules import RuleContext, passes
from engine.content.types import Definition
from engine.text import PRONOUNS, Line, Pronouns, article, near_miss
from engine.world.adoption import equip, reconcile
from engine.world.agenda import Agenda, plain
from engine.world.components import Haunt, Presence, Wearing
from engine.world.entity import Component, Entity, Scalar, looking
from engine.world.events import Announced, Event, Told
from engine.world.forgetting import forget
from engine.world.names import npc_id, player_id, room_id
from engine.world.population import Population

if TYPE_CHECKING:
    from engine.game import Game

WORLD = "world"
MAX_CASCADE = 5_000
"""How many reactions one input may set off, so that a circle of them ends."""


@dataclass(frozen=True, slots=True)
class Delivery:
    """A line on its way to one player."""

    to: str
    line: Line


def _called(call: Any) -> str:
    return f"{getattr(call, '__module__', '')}.{getattr(call, '__qualname__', repr(call))}"


class World:
    """Everything that exists, and the only way to change it."""

    def __init__(
        self,
        game: Game,
        content: ContentSet,
        seed: int = 1,
        saved: dict[str, Any] | None = None,
    ) -> None:
        self.game = game
        self.content = content
        self.tick = 0
        self.serial = 0
        self.ahead = 0
        """Minutes the clock is ahead of what the ticks say, from being turned forward."""
        self.outbox: list[Delivery] = []
        self._rng = random.Random(seed)
        self._population = Population()
        self._agenda = Agenda()
        self._queue: deque[Event] = deque()
        self._noted: dict[str, int] = {}
        if saved:
            self._load(saved)
        if WORLD not in self.entities:
            self._population.add(Entity(WORLD, WORLD))
        self.adopt(content)

    @property
    def entities(self) -> dict[str, Entity]:
        """Everything there is, by id."""
        return self._population.entities

    @property
    def rng(self) -> random.Random:
        """The world's dice. Looking gets a spare set, the same all tick long."""
        return random.Random(self.tick) if looking() else self._rng

    def attempt(self, what: str, call: Callable[..., None], *args: Any) -> bool:
        """Run one part of the rules. If it fails, note it and carry on without it.

        What it had already changed stays changed, exactly as it will on replay.
        """
        try:
            call(*args)
        except Exception:
            self._note(what, _called(call))
            return False
        return True

    def ask[T](self, what: str, instead: T, call: Callable[..., T], *args: Any) -> T:
        """Ask one part of the rules something. If it fails, note it and use ``instead``."""
        try:
            return call(*args)
        except Exception:
            self._note(what, _called(call))
            return instead

    def _note(self, what: str, part: str) -> None:
        """Log the fault being handled. Screens are drawn often, so there once a tick will do."""
        if looking() and self._noted.get(part) == self.tick:
            return
        self._noted[part] = self.tick
        self.game.log.exception(f"{what} failed", extra={"part": part})

    # --- Lookup ------------------------------------------------------------------------------

    @property
    def state(self) -> Entity:
        """The entity that holds world-wide flags and components."""
        return self.entities[WORLD]

    def part[C: Component](self, cls: type[C]) -> C:
        """A world-wide component, such as a market or a set of laws."""
        return self.state.need(cls)

    def get(self, id: str | None) -> Entity | None:
        """The entity with this id, or None."""
        return self.entities.get(id) if id else None

    def room(self, ref: str) -> Entity | None:
        """The live room for a content id such as ``quay.steps``."""
        return self.entities.get(room_id(ref))

    def npc(self, ref: str) -> Entity | None:
        """The live NPC for a content id."""
        return self.entities.get(npc_id(ref))

    def of_kind(self, kind: str) -> list[Entity]:
        """Every ``item``, ``npc``, ``player`` or ``room`` there is."""
        return self._population.of_kind(kind)

    def players(self) -> list[Entity]:
        """Players who are connected."""
        return [self.entities[id] for id in self._population.online]

    def inside(self, place: str) -> list[Entity]:
        """Everything directly in a room, a container or someone's hands."""
        return self._population.inside(place)

    def characters(self, place: str) -> list[Entity]:
        """NPCs and connected players in a room."""
        return [
            e
            for e in self.inside(place)
            if e.kind == "npc" or (e.kind == "player" and e.id in self._population.online)
        ]

    def items(self, place: str) -> list[Entity]:
        """Items directly in a room, a container or someone's hands."""
        return [e for e in self.inside(place) if e.kind == "item"]

    def worn(self, who: Entity) -> dict[str, Entity]:
        """What someone has on, by where they wear it. One thing may be in two places."""
        wearing = who.get(Wearing)
        return {
            place: item
            for place, id in (wearing.places.items() if wearing else ())
            if (item := self.get(id)) and item.place == who.id
        }

    def is_worn(self, item: Entity) -> bool:
        """Whether whoever has this has it on."""
        holder = self.get(item.place)
        return holder is not None and item in self.worn(holder).values()

    def where(self, entity: Entity) -> Entity | None:
        """The room an entity is in, looking out through containers and carriers."""
        current: Entity | None = entity
        for _ in range(16):
            if current is None or current.kind == "room":
                return current
            current = self.get(current.place)
        return None

    def where_id(self, entity: Entity) -> str | None:
        """The id of the room an entity is in, for an event that happens there."""
        room = self.where(entity)
        return room.id if room else None

    def around(self, entity: Entity) -> list[Entity]:
        """NPCs and connected players in the same place as someone, themselves among them."""
        return self.characters(entity.place or "")

    def here(self, entity: Entity) -> Entity:
        """The room an entity is in, for someone who must be in one."""
        room = self.where(entity)
        if room is None:
            raise LookupError(f"{entity.id} is nowhere")
        return room

    def definition(self, entity: Entity) -> Definition | None:
        """What was authored for an entity: its Room, Npc or Item."""
        return self.place(entity) or self.person(entity) or self.item(entity)

    def item(self, entity: Entity) -> Item | None:
        """An item's definition, or None if this is something else."""
        return self.content.find(Item, entity.proto) if entity.kind == "item" else None

    def is_container(self, entity: Entity) -> bool:
        """Whether it is an item that others can be put in."""
        item = self.item(entity)
        return item is not None and item.container

    def person(self, entity: Entity) -> Npc | None:
        """An NPC's definition, or None if this is something else."""
        return self.content.find(Npc, entity.proto) if entity.kind == "npc" else None

    def place(self, entity: Entity) -> Room | None:
        """A room's definition, or None if this is something else."""
        return self.content.find(Room, entity.proto) if entity.kind == "room" else None

    # --- Describing --------------------------------------------------------------------------

    def name(self, entity: Entity | str) -> str:
        """What to call an entity."""
        found = self.get(entity) if isinstance(entity, str) else entity
        if found is None:
            return "someone" if str(entity).startswith(("npc", "player")) else "something"
        if found.name:
            return found.name
        definition = self.definition(found)
        return str(getattr(definition, "name", "")) or found.id

    def short(self, entity: Entity) -> str:
        """What people call someone when they talk about them: *Dr. Pike*, or just *Mara*."""
        person = self.person(entity)
        name = self.name(entity)
        return (person.short or name.split()[0]) if person else name

    def label(self, entity: Entity) -> str:
        """The name with an article where one belongs: *a tin whistle*, but *Mara*."""
        name = self.name(entity)
        return article(name) if self.is_common(entity) else name

    def is_common(self, entity: Entity) -> bool:
        """Whether it goes by a common noun, so that *a* or *the* belongs before it."""
        person = self.person(entity)
        named = entity.kind != "item" and not (person and person.many)
        return not named and not self.name(entity)[:1].isupper()

    def pronouns(self, entity: Entity) -> Pronouns:
        """The pronouns to use for an entity."""
        person = self.person(entity)
        if person:
            return PRONOUNS[person.pronouns]
        if entity.kind == "player":
            return PRONOUNS.get(str(entity.vars.get("pronouns", "they")), PRONOUNS["they"])
        return PRONOUNS["it"]

    def context(
        self, actor: Entity | None = None, this: Entity | None = None, event: Event | None = None
    ) -> RuleContext:
        """What conditions and effects need in order to run for this actor and this thing."""
        here = self.where(actor) if actor else (self.where(this) if this else None)
        return RuleContext(self, actor, here, this, event)

    def can_see(self, viewer: Entity, target: Entity) -> bool:
        """Whether a character would notice something in the same room."""
        if target.kind == "player":
            return target.id in self._population.online
        definition = self.definition(target)
        if definition is None:
            return False
        rules = definition.visible if isinstance(definition, (Item, Npc)) else ()
        return not rules or passes(rules, self.context(viewer, target))

    # --- Time --------------------------------------------------------------------------------

    @property
    def minute(self) -> int:
        """Minutes since the first midnight."""
        settings = self.game.settings
        return settings.opening_minute + self.tick // settings.ticks_per_minute + self.ahead

    def turn_clock(self, minute_of_day: int) -> None:
        """Move the clock forward to the next time it is a given minute of the day.

        Nothing happens in between: people find themselves late for wherever they should be.
        """
        self.ahead += (minute_of_day - self.minute_of_day) % 1440

    @property
    def minute_of_day(self) -> int:
        """Minutes since midnight."""
        return self.minute % 1440

    @property
    def day(self) -> int:
        """The day, counted from 1."""
        return self.minute // 1440 + 1

    @property
    def clock(self) -> str:
        """The time of day as ``HH:MM``."""
        return f"{self.minute_of_day // 60:02d}:{self.minute_of_day % 60:02d}"

    def ticks(self, minutes: int) -> int:
        """How many ticks a span of world minutes lasts."""
        return max(1, minutes * self.game.settings.ticks_per_minute)

    def minutes_since(self, tick: int) -> int:
        """World minutes that have passed since a tick."""
        return (self.tick - tick) // self.game.settings.ticks_per_minute

    # --- Changing ----------------------------------------------------------------------------

    def spawn(self, item: str, place: str) -> Entity:
        """Create an item from its definition."""
        self.serial += 1
        return self._population.add(Entity(f"item/{self.serial}", "item", item, place))

    def spawn_npc(self, kind: str, place: str) -> Entity:
        """Bring in one more of a kind of creature whose definition says there are ``many``."""
        definition = self.content.need(Npc, kind)
        if not definition.many:
            raise ValueError(f"there is only one {kind}, unless it says 'many: true'")
        self.serial += 1
        entity = self._population.add(Entity(f"{npc_id(kind)}~{self.serial}", "npc", kind, place))
        entity.need(Haunt).room = place
        equip(self, entity, definition)
        return entity

    def add_player(self, name: str, place: str) -> Entity:
        """Create a player's character."""
        entity = Entity(player_id(name), "player", None, place, name)
        entity.need(Presence).first_seen = self.tick
        return self._population.add(entity)

    def set_online(self, player: Entity, online: bool) -> None:
        """Note that a player connected or left."""
        presence = player.need(Presence)
        presence.online, presence.since = online, self.tick
        if online:
            self._population.online[player.id] = None
        else:
            self._population.online.pop(player.id, None)

    def move(self, entity: Entity, place: str) -> None:
        """Change where something is. Says nothing; the caller emits the event."""
        self._population.put(entity, place)

    def destroy(self, entity: Entity) -> None:
        """Remove an entity and everything in it."""
        self._population.remove(entity)

    def forget(self, who: Entity) -> None:
        """Remove someone, all they carry, and everything anyone remembers of them."""
        self.destroy(who)
        self._agenda.drop(who.id)
        for entity in self.entities.values():
            forget(entity, who.id)

    def set_var(self, entity: Entity, name: str, value: Scalar | None) -> None:
        """Set a flag that conditions can read. None or False clears it."""
        self._must_not_be_looking("set a flag")
        if value is None or value is False:
            entity.vars.pop(name, None)
        else:
            entity.vars[name] = value

    def schedule(self, delay: int, job: str, data: dict[str, Any]) -> None:
        """Run a registered job after ``delay`` ticks. ``data`` must be plain JSON data."""
        self._must_not_be_looking("schedule a job")
        if job not in self.game.jobs:
            raise ValueError(f"there is no job called {job!r}{near_miss(job, self.game.jobs)}")
        kept = plain(job, data)
        self.serial += 1
        self._agenda.add(self.tick + max(1, delay), self.serial, job, kept)

    @staticmethod
    def _must_not_be_looking(what: str) -> None:
        if looking():
            raise RuntimeError(f"cannot {what} while the world is only being looked at")

    def due(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """Take the jobs whose time has come."""
        return self._agenda.due(self.tick)

    # --- Events ------------------------------------------------------------------------------

    def emit(self, event: Event) -> None:
        """Show an event to everyone who can perceive it, then queue reactions to it."""
        self._must_not_be_looking("emit an event")
        if self.game.events.get(event.kind) is not type(event):
            name = type(event).__name__
            raise TypeError(f"nothing knows about {name}; register it with game.add_event({name})")
        self.attempt("narration", self._narrate, event)
        self._queue.append(event)

    def _narrate(self, event: Event) -> None:
        for player, line in self.game.narrate(self, event, self._audience(event)):
            self.outbox.append(Delivery(player.id, line))

    def _audience(self, event: Event) -> list[Entity]:
        if event.to is not None:
            return [self.entities[id] for id in event.to if id in self._population.online]
        if event.place is not None:
            return [e for e in self.inside(event.place) if e.id in self._population.online]
        return self.players() if isinstance(event, Announced) else []

    def tell(self, player: Entity, words: str, tone: str = "plain") -> None:
        """Send private text to one player."""
        self.emit(Told(to=(player.id,), words=words, tone=tone))

    def show(self, player: Entity, line: Line) -> None:
        """Send a prepared line to one player."""
        if player.id in self._population.online:
            self.outbox.append(Delivery(player.id, line))

    def settle(self) -> None:
        """Run reactions until nothing is left to react to."""
        for _ in range(MAX_CASCADE):
            if not self._queue:
                return
            event = self._queue.popleft()
            for handler in self.game.handlers(type(event)):
                self.attempt("reaction", handler, self, event)
        dropped = len(self._queue)
        self._queue.clear()
        self.game.log.error("event cascade cut short", extra={"dropped": dropped})

    # --- Content -----------------------------------------------------------------------------

    def adopt(self, content: ContentSet) -> None:
        """Switch to new content, and bring everything live into line with it."""
        self.content = content
        reconcile(self, self._population)
        for settle in self.game.settlers:
            self.attempt("settling content", settle, self)

    # --- Saving ------------------------------------------------------------------------------

    def header(self) -> dict[str, Any]:
        """Everything in a snapshot except the entities."""
        version, internal, gauss = self._rng.getstate()
        return {
            "tick": self.tick,
            "serial": self.serial,
            "minute": self.minute,
            "rng": [version, list(internal), gauss],
            "agenda": self._agenda.dump(),
            **self._population.order(),
        }

    def dump_entities(self) -> dict[str, dict[str, Any]]:
        """Every entity as plain data."""
        types = self.game.components
        return {id: entity.dump(types) for id, entity in self.entities.items()}

    def snapshot(self) -> dict[str, Any]:
        """The complete state as plain data."""
        return {**self.header(), "entities": self.dump_entities()}

    def _load(self, data: dict[str, Any]) -> None:
        self.tick, self.serial, self.ahead = data["tick"], data["serial"], 0
        # Older saves have no reading of the clock, and are from when every tick was a minute.
        elapsed = self.tick + data.get("ahead", 0)
        self.ahead = data.get("minute", self.game.settings.opening_minute + elapsed) - self.minute
        version, internal, gauss = data["rng"]
        self._rng.setstate((version, tuple(internal), gauss))
        self._agenda = Agenda(data["agenda"])
        for id in data["ids"]:
            self._population.add(Entity.load(data["entities"][id], self.game.components))
        self._population.arrange(data)

    def digests(self) -> dict[str, str]:
        """A fingerprint of each entity, and of everything else, to tell where worlds differ."""
        parts = {**self.dump_entities(), "(clock, dice and order)": self.header()}
        return {
            id: hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()[:12]
            for id, part in parts.items()
        }

    def digest(self) -> str:
        """A fingerprint of the complete state. Equal digests mean identical worlds."""
        return hashlib.sha256(json.dumps(self.snapshot(), sort_keys=True).encode()).hexdigest()
