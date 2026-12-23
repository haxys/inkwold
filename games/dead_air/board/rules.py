"""The board, for those who write rules."""

from __future__ import annotations

from pydantic import Field

from engine.api import Condition, Effect, RuleContext
from games.dead_air.board.records import Record
from games.dead_air.signal import Signal, air, push


class SignalAt(Condition):
    """How much of the signal belongs to something else, from 0 to 100."""

    at_least: int = Field(ge=0, le=100)
    """From 0 to 100."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.world.part(Signal).strength >= self.at_least


class Push(Effect):
    """Strengthen what is on the signal, or weaken it with a negative number."""

    by: int = Field(ge=-100, le=100)
    """How far. Below 0 quietens it."""

    def worldwide(self) -> bool:
        return True

    def apply(self, ctx: RuleContext) -> None:
        push(ctx.world, self.by)


class OnAir(Condition):
    """A record is playing: a particular one, or one with a mood."""

    record: str = ""
    """A particular record."""
    mood: str = ""
    """Any record of this mood."""

    def test(self, ctx: RuleContext) -> bool:
        playing = ctx.world.part(Signal).record
        record = ctx.world.content.find(Record, playing)
        if record is None or (self.record and playing != self.record):
            return False
        return not self.mood or self.mood in record.moods


class Air(Effect):
    """Something is heard on every monitor in the station."""

    words: str
    """What goes out."""

    def worldwide(self) -> bool:
        return True

    def apply(self, ctx: RuleContext) -> None:
        air(ctx.world, "signal", self.words)
