"""Semantic events: what happened, never how it reads.

An event is a frozen dataclass. ``place`` says where it can be perceived; ``to`` narrows it
to particular characters. Narration (see :mod:`engine.play.narration`) turns an event into
a line for one viewer; reactions (triggers, NPC memory, game systems) read its fields.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, ClassVar


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """Something that happened. Subclass it as a frozen dataclass with a ``kind``."""

    kind: ClassVar[str] = "event"
    """The name used on the wire, in trigger ``on:`` fields and in logs."""
    memorable: ClassVar[bool] = False
    """Whether witnesses remember it."""

    actor: str | None = None
    """The id of whoever did it."""
    place: str | None = None
    """The id of the room it can be perceived in."""
    to: tuple[str, ...] | None = None
    """The only ones who perceive it, if not everyone there."""

    def data(self) -> dict[str, Any]:
        """The fields a client may use, such as for sound or animation."""
        skip = {"to"}
        return {
            f.name: value
            for f in fields(self)
            if f.name not in skip and (value := getattr(self, f.name)) not in (None, "", ())
        }

    def subjects(self) -> tuple[str, ...]:
        """Entities this event happened to, whose own triggers may react."""
        return ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Moved(Event):
    """A character left one room for another. Perceived in the room they reach."""

    kind = "moved"
    origin: str | None = None
    way: str = ""
    back: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Departed(Event):
    """A character left. Perceived in the room they left."""

    kind = "departed"
    way: str = ""
    destination: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Looked(Event):
    """A character looked at something in particular."""

    kind = "looked"
    target: str

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Taken(Event):
    """Someone picked something up."""

    kind = "taken"
    item: str
    source: str = ""

    def subjects(self) -> tuple[str, ...]:
        return (self.item,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Dropped(Event):
    """Someone put something down."""

    kind = "dropped"
    item: str
    into: str = ""

    def subjects(self) -> tuple[str, ...]:
        return (self.item, self.into) if self.into else (self.item,)


@dataclass(frozen=True, slots=True, kw_only=True)
class PutOn(Event):
    """Someone put something on, or took it in their hands to use."""

    kind = "put_on"
    item: str
    held: bool = False
    """Whether it is in their hands."""

    def subjects(self) -> tuple[str, ...]:
        return (self.item,)


@dataclass(frozen=True, slots=True, kw_only=True)
class TookOff(Event):
    """Someone took off something they had on. They still have it."""

    kind = "took_off"
    item: str
    held: bool = False
    """Whether it was in their hands."""

    def subjects(self) -> tuple[str, ...]:
        return (self.item,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Given(Event):
    """Someone gave something to someone."""

    kind = "given"
    memorable = True
    item: str
    receiver: str

    def subjects(self) -> tuple[str, ...]:
        return (self.item, self.receiver)


@dataclass(frozen=True, slots=True, kw_only=True)
class Used(Event):
    """A character used an authored action, such as ``pull``."""

    kind = "used"
    target: str
    verb: str

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Said(Event):
    """Speech. ``listener`` is set when it is aimed at someone; ``volume`` is how it is said."""

    kind = "said"
    words: str
    listener: str = ""
    volume: str = "say"

    def subjects(self) -> tuple[str, ...]:
        return (self.listener,) if self.listener else ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Emoted(Event):
    """An action described in the actor's own words."""

    kind = "emoted"
    words: str
    mine: bool = False
    """Whether whoever did it reads it as “You …”, and not as others do."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Told(Event):
    """Private text to one player: narration, answers, refusals."""

    kind = "told"
    words: str
    tone: str = "plain"


@dataclass(frozen=True, slots=True, kw_only=True)
class Announced(Event):
    """Something everyone in a place notices, or everyone everywhere if ``place`` is None."""

    kind = "announced"
    words: str
    tone: str = "story"


@dataclass(frozen=True, slots=True, kw_only=True)
class Arrived(Event):
    """A player connected."""

    kind = "arrived"


@dataclass(frozen=True, slots=True, kw_only=True)
class Left(Event):
    """A player disconnected. They stay where they were, unseen, until they return."""

    kind = "left"


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestChanged(Event):
    """A quest began, moved on, or ended for ``actor``."""

    kind = "quest_changed"
    quest: str
    stage: str
    ending: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrandChanged(Event):
    """``actor`` took on some repeated work, finished it, or gave it up."""

    kind = "errand_changed"
    errand: str
    name: str
    how: str
    """'taken', 'done' or 'given up'."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Halted(Event):
    """A player stopped short on the way somewhere, and takes in where they are."""

    kind = "halted"


@dataclass(frozen=True, slots=True, kw_only=True)
class Met(Event):
    """Two NPCs are together and take notice of each other."""

    kind = "met"
    other: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Hour(Event):
    """The world clock struck an hour. Perceived by no one directly."""

    kind = "hour"
    hour: int
    day: int


ENGINE_EVENTS: tuple[type[Event], ...] = (
    Moved,
    Departed,
    Looked,
    Taken,
    Dropped,
    PutOn,
    TookOff,
    Given,
    Used,
    Said,
    Emoted,
    Told,
    Announced,
    Arrived,
    Left,
    QuestChanged,
    Met,
    Hour,
    Halted,
)
