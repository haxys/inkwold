"""The tide: twice a day the water comes back for the low ground.

Rooms tagged ``low`` flood at ordinary high water and ``mid`` rooms at the top of it. The
sea is also slowly returning: ``sea_rise`` on the world lifts every tide. Anyone caught is
carried to dry ground and may lose something to the wrack line, where others can find it.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from functools import lru_cache

from engine.api import (
    Announced,
    Component,
    Condition,
    Effect,
    Entity,
    Game,
    Item,
    Panel,
    Room,
    Row,
    RuleContext,
    Turn,
    World,
    command,
    evict,
    room_id,
    text,
)

PERIOD = 720
LOW_WATER_MINUTE = 420
# At 0.6 the low ground is dry for six and three quarter hours in twelve, as Aldous Venn says.
FLOODS_AT = {"low": 0.6, "mid": 0.93}
WARNINGS = (45, 15)
STREWN = 6
UNWISE_MINUTES = 45


@dataclass(slots=True)
class Tide(Component):
    """Which rooms are under water, and which warnings have been given this cycle."""

    flooded: list[str] = field(default_factory=list)
    warned: list[str] = field(default_factory=list)


def level_at(world: World, minute: int) -> float:
    """Height of the water from 0 to 1, before the sea's own return is added."""
    return _height(minute % PERIOD, _swell(world))


def _swell(world: World) -> float:
    rise = world.state.vars.get("sea_rise", 0)
    return rise / 100 if isinstance(rise, (int, float)) else 0.0


def _height(minute: int, swell: float) -> float:
    phase = 2 * math.pi * (minute - LOW_WATER_MINUTE) / PERIOD
    return min(1.0, (1 - math.cos(phase)) / 2 + swell)


def level(world: World) -> float:
    return level_at(world, world.minute)


def rising(world: World) -> bool:
    return level_at(world, world.minute + 1) >= level_at(world, world.minute)


def threshold(world: World, room: Entity) -> float | None:
    definition = world.place(room)
    tags = definition.tags if definition else ()
    return next((height for tag, height in FLOODS_AT.items() if tag in tags), None)


def minutes_until(world: World, height: float, above: bool) -> int:
    """Minutes until the water is next above, or no longer above, a height."""
    return _wait(world.minute % PERIOD, _swell(world), height, above)


@lru_cache(maxsize=4096)
def _wait(minute: int, swell: float, height: float, above: bool) -> int:
    for ahead in range(PERIOD + 1):
        if (_height(minute + ahead, swell) >= height) is above:
            return ahead
    return PERIOD


def is_flooded(world: World, room: str) -> bool:
    return room in world.part(Tide).flooded


def dry_ground(world: World, room: Entity) -> Entity | None:
    """The nearest room the water does not reach."""
    queue, seen = deque([room.id]), {room.id}
    while queue:
        current = world.get(queue.popleft())
        definition = world.place(current) if current else None
        if current is None or definition is None:
            continue
        if threshold(world, current) is None:
            return current
        for exit in definition.exits.values():
            if exit.when:
                continue  # The sea has no key.
            target = room_id(exit.to)
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return None


def wrack_line(world: World) -> Entity | None:
    rooms = world.content.all(Room).items()
    return next((world.room(ref) for ref, room in rooms if "wrackline" in room.tags), None)


def flow(world: World) -> None:
    """Flood and drain rooms as the level passes their height."""
    tide, height = world.part(Tide), level(world)
    for ref in world.content.all(Room):
        room = world.room(ref)
        limit = threshold(world, room) if room else None
        if room is None or limit is None:
            continue
        under = room.id in tide.flooded
        if height >= limit and not under:
            tide.flooded.append(room.id)
            tide.warned = [w for w in tide.warned if not w.startswith(room.id)]
            _flood(world, room)
        elif height < limit and under:
            tide.flooded.remove(room.id)
            _drain(world, room)
        elif not under and rising(world):
            _warn(world, room, limit, tide)


def _warn(world: World, room: Entity, limit: float, tide: Tide) -> None:
    left = minutes_until(world, limit, above=True)
    for mark in WARNINGS:
        key = f"{room.id}@{mark}"
        if left <= mark and key not in tide.warned:
            tide.warned.append(key)
            urgent = mark == min(WARNINGS)
            words = (
                "Water is running in the channels on both sides of you. Leave now."
                if urgent
                else "The ground shines. A thin sheet of water slides past your feet, going inland."
            )
            world.emit(Announced(place=room.id, words=words, tone="warning"))
            break


def _flood(world: World, room: Entity) -> None:
    refuge = dry_ground(world, room)
    shore = wrack_line(world)
    if refuge is None:
        return
    for person in world.characters(room.id):
        if person.kind == "player" and shore:
            _lose_something(world, person, shore)
    evict(world, room, refuge, "The tide takes your feet from under you and carries you in.")
    place = world.place(room)
    grown = {stock.item for stock in place.stock} if place else set()
    if shore:
        for item in world.items(room.id):
            definition = world.item(item)
            if definition and not definition.fixed and item.proto not in grown:
                world.move(item, shore.id)


def _lose_something(world: World, player: Entity, shore: Entity) -> None:
    """The sea takes the bulkiest loose thing. Things that matter to a story stay put."""
    loose = [
        (definition.bulk, item)
        for item in world.items(player.id)
        if (definition := world.item(item))
        and definition.bulk
        and "keepsake" not in definition.tags
    ]
    if loose:
        item = max(loose, key=lambda pair: (pair[0], pair[1].id))[1]
        world.move(item, shore.id)
        world.tell(
            player,
            f"The water has your {world.name(item)}. Such things wash up at {world.name(shore)}.",
            "warning",
        )


def _drain(world: World, room: Entity) -> None:
    """Falling water leaves things behind, more of them the lower the ground."""
    finds = sorted(ref for ref, item in world.content.all(Item).items() if "flotsam" in item.tags)
    present = len(world.items(room.id))
    definition = world.place(room)
    if not finds or present >= STREWN or definition is None or "low" not in definition.tags:
        return
    for _ in range(world.rng.randrange(1, 4)):
        world.spawn(world.rng.choice(finds), room.id)


def describe(world: World) -> str:
    height, up = level(world), rising(world)
    low = FLOODS_AT["low"]
    if height >= low:
        left = minutes_until(world, low, above=False)
        return f"The flats are under water. They should clear in {_span(left)}."
    if up:
        left = minutes_until(world, low, above=True)
        return f"Rising. The flats are safe for {_span(left)}."
    left = minutes_until(world, low, above=True)
    return f"Falling. The flats are safe for {_span(left)}."


def almanac(world: World, _player: Entity) -> str:
    """What the time of day means for anyone going out."""
    return f"Tide: {describe(world)[:1].lower()}{describe(world)[1:]}"


@command(
    "tide",
    help="See what the water is doing, and when it turns.",
    verbs=["tides", "water", "when is low tide", "when is high tide", "when is low water",
           "when is high water", "when does the tide turn", "is the tide in", "is the tide out"],
    group="Knowing",
    details="“time” says it too. The Tide panel shows it all the while.",
)  # fmt: skip
def tide_(turn: Turn) -> None:
    world, turns = turn.world, PERIOD // 2
    to_low = (LOW_WATER_MINUTE - world.minute) % PERIOD
    to_high = (LOW_WATER_MINUTE + turns - world.minute) % PERIOD
    turn.tell(describe(world))
    turn.tell(f"Low water is in {_span(to_low)}, and high water in {_span(to_high)}.")


def _think_twice(world: World, _walker: Entity, destination: Entity, _way: str) -> str | None:
    limit = threshold(world, destination)
    if limit is None or not rising(world) or level(world) >= limit:
        return None
    left = minutes_until(world, limit, above=True)
    if left > UNWISE_MINUTES:
        return None
    return f"The tide is coming in, and it will cover the ground ahead in {_span(left)}."


def _span(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} minutes"
    hours = minutes / 60
    return f"about {round(hours)} hour{'s' if round(hours) != 1 else ''}"


class Flooded(Condition):
    """This room, or a named kind of ground (low or mid), is under water."""

    ground: str = "low"
    """Which ground: 'low' or 'mid'."""

    def test(self, ctx: RuleContext) -> bool:
        return level(ctx.world) >= FLOODS_AT.get(self.ground, 1.0)


class RaiseSea(Effect):
    """Lift every tide from now on, by a percentage of its full height."""

    by: int
    """How far, as a share of the full tide."""

    def worldwide(self) -> bool:
        return True

    def apply(self, ctx: RuleContext) -> None:
        old = ctx.world.state.vars.get("sea_rise", 0)
        total = (old if isinstance(old, int) else 0) + self.by
        ctx.world.state.vars["sea_rise"] = max(0, min(20, total))


def _bar_the_way(world: World, actor: Entity, thing: Entity | None, way: str) -> str | None:
    if thing and is_flooded(world, thing.id):
        limit = threshold(world, thing) or 0.0
        left = minutes_until(world, limit, above=False)
        return f"That way is under water. It should clear in {_span(left)}."
    return None


def _panel(world: World, player: Entity) -> list[Row]:
    return [Row("Water", (text(describe(world)),), round(level(world), 2))]


def install(game: Game) -> None:
    game.add_component("tide", Tide)
    game.add_system("tide", flow, every=3)
    game.add_guard("move", _bar_the_way)
    game.add_caution(_think_twice)
    game.add_almanac(almanac)
    game.add_command(tide_)
    game.add_condition("flooded", Flooded)
    game.add_effect("raise_sea", RaiseSea)
    game.add_panel(Panel("tide", "Tide", _panel, order=10))
    game.add_mechanic("tide", "Water covers the low ground twice a day.")
