"""Gathering: seams, trees and patches of things that grow back."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import Field

from engine.api import (
    Component,
    ContentType,
    Definition,
    Entity,
    Event,
    Game,
    Item,
    ItemRef,
    Line,
    Panel,
    Reader,
    Refused,
    RoomRef,
    Row,
    Turn,
    View,
    World,
    begin_task,
    carried,
    choice_slot,
    command,
    link,
    listing,
    room_for,
    text,
)


class Source(Definition):
    """A place where people can get something by working for it."""

    name: str
    """What it is, with 'a' or 'some': 'a seam of iron ore'."""
    room: RoomRef
    """Where it is."""
    item: ItemRef
    """What comes out of it."""
    verb: Literal["gather", "mine", "cut", "pick", "dig"] = "gather"
    """How it is got."""
    tool: ItemRef | None = None
    """What someone must have with them, if anything."""
    holds: int = Field(default=4, ge=1, le=50)
    """How much each person can take before it needs time."""
    every: int = Field(default=15, ge=1, le=2880)
    """Minutes for one more to come back."""
    seconds: int = Field(default=3, ge=1, le=60)
    """How long each takes to get."""


@dataclass(slots=True)
class Gathered(Component):
    """What someone has taken from where lately. Each person finds their own."""

    taken: dict[str, list[int]] = field(default_factory=dict)
    """For each source: how many are missing, and the tick they were last counted."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Foraged(Event):
    """Someone got something out of the ground or off a bush. ``proto`` is its kind."""

    kind = "foraged"
    item: str
    proto: str


def left_in(world: World, who: Entity, ref: str, source: Source) -> int:
    """How much is there for someone now."""
    record = who.get(Gathered)
    missing, since = (record.taken.get(ref) if record else None) or (0, 0)
    return min(source.holds, source.holds - missing + world.minutes_since(since) // source.every)


def _take(world: World, who: Entity, ref: str, source: Source) -> None:
    record, now = who.need(Gathered), world.tick
    left = left_in(world, who, ref, source)
    _, since = record.taken.get(ref) or (0, now)
    if left >= source.holds:
        since = now
    else:  # Keep what has already gone towards the next one.
        since += world.minutes_since(since) // source.every * world.ticks(source.every)
    record.taken[ref] = [source.holds - left + 1, since]


def _here(world: World, who: Entity) -> dict[str, Source]:
    here = world.where(who)
    every = world.content.all(Source).items()
    return {ref: s for ref, s in every if here and s.room == here.proto}


@command(
    "gather",
    "",
    "{source:source}",
    help="Get something that grows here, or that is in the ground.",
    verbs=["harvest", "mine", "cut", "pick", "forage", "dig"],
    group="Making",
    details="You go on until there is no more or you do something else. It comes back with time, "
    "and what other people take makes no difference to you.",
)
def gather(turn: Turn) -> None:
    world, player = turn.world, turn.player
    found = _here(world, player)
    if not found:
        raise Refused("There's nothing here to gather.")
    ref = turn.text("source") if turn.has("source") else ""
    if not ref:
        ref = max(found, key=lambda r: left_in(world, player, r, found[r]) > 0)
    source = found[ref]
    if source.tool and not carried(world, player, source.tool):
        tool = world.content.need(Item, source.tool).name
        raise Refused(f"You need a {tool} for that.")
    if left_in(world, player, ref, source) <= 0:
        raise Refused(f"You've had all you can from {source.name} for now. Give it time.")
    turn.tell(f"You set about {source.name}.")
    _start(world, player, ref, source)


def _start(world: World, who: Entity, ref: str, source: Source) -> None:
    begin_task(world, who, "gather", source.seconds, {"source": ref}, "hard at work")


def _gather(world: World, who: Entity, data: dict[str, Any]) -> None:
    ref = str(data["source"])
    source = world.content.find(Source, ref)
    if source is None or left_in(world, who, ref, source) <= 0:
        return
    item = world.spawn(source.item, who.place or "")
    if not room_for(world, who, item):
        world.destroy(item)
        world.tell(who, "You can't carry any more.", "warning")
        return
    _take(world, who, ref, source)
    world.move(item, who.id)
    world.emit(Foraged(actor=who.id, place=who.place, item=item.id, proto=source.item))
    if left_in(world, who, ref, source) > 0:
        _start(world, who, ref, source)
    else:
        world.show(who, Line("told", [text("That's all there is for now.")], "quiet"))


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    if thing.kind != "room":
        return ""
    found = [s for ref, s in _here(world, viewer).items() if left_in(world, viewer, ref, s) > 0]
    return f"For the taking: {listing([s.name for s in found])}." if found else ""


def _rows(world: World, player: Entity) -> list[Row]:
    rows = []
    for ref, source in _here(world, player).items():
        left = left_in(world, player, ref, source)
        name = source.name.partition(" ")[2]
        spans = (link(source.verb.capitalize(), f"{source.verb} {name}"), text(f", {left} left"))
        rows.append(Row(name.capitalize(), spans if left else (text("nothing yet"),)))
    return rows


def _choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    found = {}
    for ref, source in _here(reader.world, reader.player).items():
        kind = reader.world.content.need(Item, source.item)
        found[ref] = (source.name, kind.name, *kind.nouns)
    return found


def _foraged(event: Foraged, view: View) -> Line:
    words = "{actor get} {a item}."
    return view.line(event, words, "quiet", item=event.item)


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "source",
            Source,
            "sources.yaml",
            "Where people can get something by working for it.",
            "name: some dry sticks\nroom: {room}\nitem: {item}\n",
        )
    )
    game.add_component("gathered", Gathered)
    game.add_event(Foraged, _foraged)
    game.add_task("gather", _gather)
    game.add_slot(choice_slot("source", "something here", _choices, "There's no “{}” to gather."))
    game.add_command(gather)
    game.add_describer(_look)
    game.add_panel(Panel("gathering", "For the taking", _rows, order=8, pinned=True))
    game.add_mechanic("gathering", "What grows and what is in the ground can be had for work.")
