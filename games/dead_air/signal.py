"""What is going out: records, voices, and the silence between them.

The station has one signal. Something is always listening on it, and silence is how it gets
in. ``strength`` is how much of it there is, from 0 to 100. Quiet lets it grow and a live
voice drives it back, so the crew decide how much they want to hear.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.api import Component, Entity, Event, Line, Room, View, World, strong, text

GRACE = 2
"""Minutes of quiet nobody notices."""
CREEP = 1.6
EBB = 0.35
VOICE_COVERS = 2
"""Minutes a spoken sentence keeps the air alive."""
VOICE_PUSHES = 4.0
LIMIT = 100.0
FLOOR_PER_HOUR = 4


@dataclass(slots=True)
class Signal(Component):
    """The state of the board, shared by everyone at the station."""

    strength: float = 0.0
    record: str = ""
    record_ends: int = 0
    cued: str = ""
    open_mic: bool = False
    voice_until: int = 0
    patched: str = ""
    """The NPC whose telephone call is on the air."""
    quiet_since: int = 0
    longest_quiet: int = 0
    played: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True, kw_only=True)
class Aired(Event):
    """Something went out on the air. ``source`` is record, voice, call, news or signal."""

    kind = "aired"
    source: str
    words: str


def narrate(event: Aired, view: View) -> Line | None:
    if event.source == "voice" and view.is_reader(event.actor):
        return None
    if event.source == "signal":
        spans = [text("Under the hiss, on the monitor: "), strong(event.words)]
        return Line("aired", spans, "story", event.data())
    here = view.world.where(view.viewer)
    if event.source in {"voice", "call"} and here and here.id == event.place:
        return None  # They heard it said in the room.
    who = view.ref(event.actor) if event.actor and event.source in {"voice", "call"} else []
    spans = [text("On the air, "), *who, text(": ")] if who else [text("On the air: ")]
    return Line("aired", [*spans, text(event.words)], "speech" if who else "story", event.data())


def listeners(world: World) -> tuple[str, ...]:
    """Everyone within earshot of a monitor speaker."""
    rooms = {
        entity.id
        for ref, room in world.content.all(Room).items()
        if "monitor" in room.tags and (entity := world.room(ref))
    }
    return tuple(p.id for p in world.players() if p.place in rooms)


def air(world: World, source: str, words: str, actor: Entity | None = None) -> None:
    world.emit(
        Aired(
            actor=actor.id if actor else None,
            place=actor.place if actor else None,
            to=listeners(world),
            source=source,
            words=words,
        )
    )


def sounding(world: World) -> bool:
    """Whether anything at all is going out."""
    signal = world.part(Signal)
    return bool(signal.record or signal.patched) or signal.voice_until > world.tick


def quiet_for(world: World) -> int:
    """Minutes of dead air so far."""
    return 0 if sounding(world) else world.minutes_since(world.part(Signal).quiet_since)


def push(world: World, by: float) -> None:
    signal = world.part(Signal)
    signal.strength = min(LIMIT, max(0.0, signal.strength + by))


def pass_minute(world: World, floor: float) -> None:
    """Let the thing on the signal gain or lose a minute's worth of ground."""
    signal = world.part(Signal)
    if sounding(world):
        signal.quiet_since = world.tick
        if signal.strength > floor:
            push(world, -EBB)
    else:
        quiet = quiet_for(world)
        signal.longest_quiet = max(signal.longest_quiet, quiet)
        if quiet > GRACE:
            push(world, CREEP)
    if signal.strength < floor:
        push(world, min(0.5, floor - signal.strength))
