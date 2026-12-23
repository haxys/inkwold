"""What content can ask and note about groups."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from engine.content.rules import Condition, Effect, RuleContext
from engine.content.types import Ref
from engine.play.groups.roll import Group, companions, group_of
from engine.world.entity import Scalar


class Together(Condition):
    """The player has companions with them here."""

    at_least: int = Field(default=2, ge=2, le=50)
    """How many there must be, counting the player."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and len(companions(ctx.world, ctx.actor)) + 1 >= self.at_least


def _group(ctx: RuleContext, kind: str) -> Group | None:
    return group_of(ctx.world, ctx.actor, kind) if ctx.actor else None


class InGroup(Condition):
    """The player is in a group of some kind. With 'flag', the group has that flag set."""

    group: Annotated[str, Ref("group")]
    """Which kind of group."""
    flag: str = ""
    """A flag that 'mark_group' sets."""
    at_least: int | None = None
    """The number the flag must have reached."""

    def test(self, ctx: RuleContext) -> bool:
        group = _group(ctx, self.group)
        if group is None or not self.flag:
            return group is not None
        value = group.flags.get(self.flag)
        if self.at_least is not None:
            return isinstance(value, (int, float)) and value >= self.at_least
        return bool(value)


class MarkGroup(Effect):
    """Set a flag on the player's group, or add to a number kept in one."""

    group: Annotated[str, Ref("group")]
    """Which kind of group."""
    name: str
    """The flag, a word of your choosing."""
    to: Scalar = True
    """The value to give it. false clears it."""
    by: int | None = None
    """How much to add to it, in place of giving it a value."""

    def apply(self, ctx: RuleContext) -> None:
        group = _group(ctx, self.group)
        if group is None:
            return
        old = group.flags.get(self.name, 0)
        value = self.to if self.by is None else (old if isinstance(old, int) else 0) + self.by
        if value is False:
            group.flags.pop(self.name, None)
        else:
            group.flags[self.name] = value
