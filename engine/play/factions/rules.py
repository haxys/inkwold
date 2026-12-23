"""What content can ask and do about factions."""

from __future__ import annotations

from pydantic import Field

from engine.content.rules import Condition, Effect, RuleContext
from engine.play.factions.definition import Faction, FactionRef
from engine.play.factions.standing import faction_of, join, leave, please, rank_in, standing_of


class HasStanding(Condition):
    """A faction thinks at least this well of the player."""

    faction: FactionRef
    """Which faction."""
    at_least: int = Field(ge=-100, le=1000)
    """From -100 to 1000. Everyone starts at 0."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and standing_of(ctx.actor, self.faction) >= self.at_least


class IsMember(Condition):
    """The player belongs to a faction. Leave out 'faction' for any."""

    faction: FactionRef | None = None
    """Which faction."""
    rank: int = Field(default=1, ge=1, le=20)
    """The least their rank may be. The lowest is 1."""

    def test(self, ctx: RuleContext) -> bool:
        faction = faction_of(ctx.world, ctx.actor) if ctx.actor else None
        if ctx.actor is None or faction is None or self.faction not in (None, faction.id):
            return False
        return rank_in(faction, standing_of(ctx.actor, faction.id)) >= self.rank


class ChangeStanding(Effect):
    """Have a faction think better or worse of the player."""

    faction: FactionRef
    """Which faction."""
    by: int = Field(ge=-1000, le=1000)
    """How much. When it is more, the faction's rivals think a little worse of them."""

    def apply(self, ctx: RuleContext) -> None:
        self.repeat(ctx, 1)

    def repeat(self, ctx: RuleContext, times: int) -> None:
        faction = ctx.world.content.find(Faction, self.faction)
        if ctx.actor and faction:
            please(ctx.world, ctx.actor, faction, self.by * times)


class JoinFaction(Effect):
    """Take the player into a faction. They leave any other."""

    faction: FactionRef
    """Which faction."""

    def apply(self, ctx: RuleContext) -> None:
        faction = ctx.world.content.find(Faction, self.faction)
        if ctx.actor and faction:
            join(ctx.world, ctx.actor, faction)


class LeaveFaction(Effect):
    """Have the player leave their faction, which then thinks half as much of them."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            leave(ctx.world, ctx.actor)
