"""Records: finding them, cueing them, and playing them."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import Field

from engine.api import (
    Definition,
    Effects,
    Entity,
    Found,
    Item,
    ItemRef,
    Match,
    Reader,
    Slot,
    Turn,
    Word,
    World,
    best_named,
    carried,
    command,
    key_words,
    one_of,
    run,
)
from games.dead_air.board.desk import at_board
from games.dead_air.shift import Shift, is_crew
from games.dead_air.signal import Signal, air, push


class Record(Definition):
    """Something that can be played on the air."""

    item: ItemRef = Field(description="The sleeve or reel it is on.")
    title: str
    """What it is called on the sleeve."""
    artist: str = ""
    """Who recorded it."""
    minutes: int = Field(ge=1, le=60, description="How long a side lasts.")
    moods: tuple[str, ...] = Field(default=(), description="What callers might ask for.")
    sound: str = Field(description="What is heard on the monitors when it starts.")
    pull: int = Field(default=0, ge=-50, le=50, description="Change in what is on the signal.")
    do: Effects = ()
    """What happens when it starts to play."""


def in_reach(world: World, player: Entity, item: str) -> bool:
    here = world.where(player)
    return bool(carried(world, player, item)) or bool(
        here and item in [e.proto for e in world.items(here.id)]
    )


def _at_hand(reader: Reader) -> dict[str, Record]:
    """The records this player could put on now."""
    world = reader.world
    return {
        ref: record
        for ref, record in world.content.all(Record).items()
        if in_reach(world, reader.player, record.item)
    }


def _find_record(reader: Reader, query: Sequence[Word]) -> Match:
    world, near = reader.world, _at_hand(reader)
    asked = [word for word in query if word.low not in {"record", "side", "up"}]
    cued = world.part(Signal).cued
    if cued and [word.low for word in asked] in (["it"], ["that"]):
        return Found(cued)
    wanted = key_words(asked)
    named = (
        (ref, [record.title, record.artist, *_words_for(world, record)])
        for ref, record in near.items()
    )
    return one_of(
        best_named(wanted, named) if wanted else list(near),
        lambda ref: (near[ref].title, near[ref].title.lower()),
        "You haven't got that here. The records are in the library, down the hall.",
    )


RECORD = Slot(
    "record",
    "a record you have with you",
    _find_record,
    lambda reader: [record.title for record in _at_hand(reader).values()],
)


def _words_for(world: World, record: Record) -> list[str]:
    """What the thing it is on is called, leaving out what every record is called."""
    item = world.content.need(Item, record.item)
    return [item.name, *(n for n in item.nouns if n not in ("record", "sleeve", "album"))]


@command(
    "cue",
    "{record:record}",
    "up {record:record}",
    help="Get a record ready to play.",
    verbs=["put on", "load", "thread"],
    group="On the air",
    details="You need the record with you, in the studio. A cued record waits until you “air” "
    "it, or starts by itself when the one playing runs out.",
)
def cue(turn: Turn) -> None:
    if not at_board(turn):
        return
    ref = turn.text("record")
    record = turn.world.content.need(Record, ref)
    turn.world.part(Signal).cued = ref
    said = f"You set the needle just short of the music. “{record.title}” is cued."
    if not turn.world.part(Signal).record:
        said += " Nothing is playing, so “air” it when you want it."
    turn.tell(said)


@command(
    "air",
    "",
    "{record:record}",
    help="Start the record you have cued.",
    verbs=["play", "start", "start the record", "roll it"],
    group="On the air",
    details="Whatever was playing fades out. Name a record you have with you to cue and start "
    "it in one move.",
)
def air_(turn: Turn) -> None:
    if not at_board(turn):
        return
    signal = turn.world.part(Signal)
    ref = turn.text("record") if turn.has("record") else signal.cued
    if not ref:
        turn.tell("Nothing is cued. “Cue” a record you have with you.")
        return
    spin(turn.world, ref, turn.player)


def spin(world: World, ref: str, by: Entity | None) -> None:
    """Start a record, over whatever was playing."""
    signal, record = world.part(Signal), world.content.find(Record, ref)
    if record is None:
        return
    repeated = ref in signal.played
    signal.record, signal.cued = ref, ""
    signal.record_ends = world.tick + world.ticks(record.minutes)
    signal.played.append(ref)
    air(world, "record", record.sound)
    push(world, record.pull)
    for player in world.players():
        if is_crew(world, player):
            run(record.do, world.context(player))
    if repeated and by:
        world.tell(by, "You've played that already tonight. Somebody will have noticed.", "quiet")


@command(
    "lift",
    help="Stop the record that is playing.",
    verbs=["lift the needle", "stop the record", "lift needle", "fade out"],
    group="On the air",
    details="Nothing goes out then unless somebody speaks. Sometimes that's the point.",
)
def lift(turn: Turn) -> None:
    signal = turn.world.part(Signal)
    if not at_board(turn):
        return
    if not signal.record:
        turn.tell("Nothing is playing.")
        return
    signal.record = ""
    signal.quiet_since = turn.world.tick
    air(turn.world, "record", "The music stops in the middle of a bar.")


def turn_side(world: World) -> None:
    """End a record that has run out, and start whatever was cued behind it."""
    signal = world.part(Signal)
    if not world.part(Shift).running or not signal.record or world.tick < signal.record_ends:
        return
    signal.record, signal.quiet_since = "", world.tick
    if signal.cued:
        spin(world, signal.cued, None)
    else:
        air(world, "record", "The needle runs into the gap, and goes round, and goes round.")
