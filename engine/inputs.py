"""Everything that can reach a world from outside. A journal of these is a world's history."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from engine.content.contentset import Change


class Input(BaseModel):
    """Something from outside that changes the world. Everything here is journalled."""

    model_config = ConfigDict(frozen=True)


class Join(Input):
    """A player connects, being created if new."""

    type: Literal["join"] = "join"
    name: str
    grants: tuple[str, ...] = ()


class Leave(Input):
    """A player disconnects."""

    type: Literal["leave"] = "leave"
    player: str


class Forget(Input):
    """A player's character is deleted, for good."""

    type: Literal["forget"] = "forget"
    player: str


class Say(Input):
    """A line typed by a player."""

    type: Literal["line"] = "line"
    player: str
    text: str


class Tick(Input):
    """Time passes."""

    type: Literal["tick"] = "tick"


class Publish(Input):
    """Content changed, by a builder or on disk."""

    type: Literal["publish"] = "publish"
    changes: tuple[tuple[str, str, Any], ...]

    @classmethod
    def of(cls, changes: Iterable[Change]) -> Publish:
        """The input that brings these changes about."""
        return cls(changes=tuple((change.type, change.id, change.raw) for change in changes))


class Authorise(Input):
    """A player's permissions or standing were changed by an administrator."""

    type: Literal["authorise"] = "authorise"
    player: str
    grants: tuple[str, ...] | None = None
    mute_minutes: int | None = None


class Summon(Input):
    """An administrator or builder is moved straight to a room."""

    type: Literal["summon"] = "summon"
    player: str
    room: str


class Broadcast(Input):
    """An administrator speaks to everyone."""

    type: Literal["broadcast"] = "broadcast"
    words: str


class TurnClock(Input):
    """An administrator or builder skips to a time of day."""

    type: Literal["turn_clock"] = "turn_clock"
    minute_of_day: int


AnyInput = Annotated[
    Join | Leave | Forget | Say | Tick | Publish | Authorise | Summon | Broadcast | TurnClock,
    Field(discriminator="type"),
]
INPUTS: TypeAdapter[AnyInput] = TypeAdapter(AnyInput)
