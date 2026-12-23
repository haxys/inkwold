"""News off the wire, and reading it out."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import Field

from engine.api import (
    Announced,
    ClockTime,
    Definition,
    Effects,
    Line,
    Match,
    Prose,
    Reader,
    Room,
    Slot,
    Turn,
    Word,
    World,
    best_named,
    command,
    key_words,
    link,
    minutes,
    one_of,
    read,
    run,
    text,
)
from games.dead_air.board.desk import at_board
from games.dead_air.lines.tonight import Lines, tonight
from games.dead_air.shift import due, elapsed, once
from games.dead_air.signal import Signal, air, push

NEWS_COVERS = 3


class Bulletin(Definition):
    """A strip off the teletype that can be read on the air."""

    title: str
    """The headline on the strip."""
    at: ClockTime
    """When it comes in, as HH:MM."""
    text: Prose
    """What gets read out."""
    do: Effects = Field(default=(), description="What happens if it is read out.")


def print_strips(world: World, lines: Lines) -> None:
    """Print whatever is due by now, within hearing of the newsroom."""
    for ref, bulletin in world.content.all(Bulletin).items():
        if elapsed(world) >= due(minutes(bulletin.at)) and once(world, f"bulletin {ref}"):
            lines.strips.append(ref)
            _hammer(world)


def _hammer(world: World) -> None:
    words = "The teletype in the newsroom hammers for a moment, and stops."
    for ref, room in world.content.all(Room).items():
        place = world.room(ref)
        if place and ("monitor" in room.tags or "wire" in room.tags):
            world.emit(Announced(words=words, tone="quiet", place=place.id))


def _strips(world: World) -> dict[str, Bulletin]:
    """What has come in tonight, oldest first."""
    found = ((ref, world.content.find(Bulletin, ref)) for ref in tonight(world).strips)
    return {ref: bulletin for ref, bulletin in found if bulletin}


def _find_strip(reader: Reader, query: Sequence[Word]) -> Match:
    strips = _strips(reader.world)
    wanted = [word for word in key_words(query) if word != "bulletin"]
    return one_of(
        best_named(wanted, ((ref, [strip.title]) for ref, strip in strips.items())),
        lambda ref: (strips[ref].title, strips[ref].title.lower()),
        "There's no strip like that. The teletype is in the newsroom: “wire”.",
    )


STRIP = Slot(
    "strip",
    "a bulletin from the teletype",
    _find_strip,
    lambda reader: [strip.title for strip in _strips(reader.world).values()],
)


@command(
    "wire",
    help="Read what has come in on the teletype.",
    verbs=["teletype", "read the wire", "read teletype", "check the wire", "strips"],
    group="On the air",
    details="In the newsroom. Not everything on the wire is news, and not all of it is new.",
)
def wire(turn: Turn) -> None:
    world = turn.world
    room = world.place(turn.here)
    if room is None or "wire" not in room.tags:
        turn.tell("The teletype is in the newsroom.")
        return
    if not tonight(world).strips:
        turn.tell("Blank paper, and a warm smell of oil.")
    for ref, bulletin in _strips(world).items():
        said = read(bulletin.text, world.context(turn.player))
        title = link(bulletin.title, f"broadcast {bulletin.title}")
        turn.show(Line("strip", [title, text(f". {said}")]))
        turn.player.vars[f"read_{ref.partition('.')[2]}"] = True


@command(
    "broadcast",
    "{strip:strip}",
    help="Read a bulletin out on the air.",
    verbs=["read out", "announce", "bulletin"],
    group="On the air",
    details="From the studio. People act on what they hear, so read it to yourself first.",
)
def broadcast(turn: Turn) -> None:
    if not at_board(turn):
        return
    world, ref = turn.world, turn.text("strip")
    bulletin = world.content.need(Bulletin, ref)
    signal = world.part(Signal)
    signal.voice_until = world.tick + world.ticks(NEWS_COVERS)
    air(world, "news", read(bulletin.text, world.context(turn.player)))
    push(world, -4)
    if once(world, f"broadcast {ref}"):
        run(bulletin.do, world.context(turn.player))
    else:
        turn.tell("You've read that one tonight already.", "quiet")
