"""Who may be fought, and who is fighting."""

from __future__ import annotations

from engine.api import Entity, Refused, Row, Turn, World, level, most, text
from games.cairnhold.vitals.creatures import foe_of
from games.cairnhold.vitals.fights import Fight, holder_of, in_arena
from games.cairnhold.vitals.gauges import HEALTH


def may_harm(world: World, who: Entity, target: Entity) -> str | None:
    """Why someone can't attack someone else, or None if they can."""
    if target is who:
        return "You have enough to contend with."
    if target.kind == "player":
        if in_arena(world, who) and in_arena(world, target):
            return None
        return f"Not here. If you want to try {world.name(target)}, take it to the ring."
    if foe_of(world, target):
        return None
    return f"You have no quarrel with {world.name(target)}."


def pick(turn: Turn) -> Entity:
    """Whoever was named, or whoever they are already fighting, or the only one to fight."""
    world, player = turn.world, turn.player
    if turn.has("who"):
        target = turn.entity("who")
    else:
        near = [e for e in world.characters(turn.here.id) if e is not player]
        current = [e for e in near if e.id == player.need(Fight).target]
        at_me = [e for e in near if (f := e.get(Fight)) and f.target == player.id]
        foes = current or [e for e in near if foe_of(world, e)] or at_me
        if not foes:
            raise Refused("There's nothing here to fight.")
        target = foes[0]
    if reason := may_harm(world, player, target):
        raise Refused(reason)
    return target


def rows(world: World, player: Entity) -> list[Row]:
    """Everyone in the fight but you, and how they are doing."""
    mine = player.get(Fight)
    rows = [Row("You", (text("held fast"),))] if holder_of(world, player) else []
    for other in world.around(player):
        fight = other.get(Fight)
        if (
            other is player
            or fight is None
            or not (fight.target == player.id or (mine and mine.target == other.id))
        ):
            continue
        now, full = level(world, other, HEALTH), most(world, other, HEALTH)
        if not full:
            continue
        state = "off balance" if fight.open > world.tick else _state(now / full)
        rows.append(Row(world.name(other).capitalize(), (text(state),), now / full))
    return rows


def _state(share: float) -> str:
    marks = ((0.95, "unhurt"), (0.6, "bleeding"), (0.3, "badly hurt"))
    return next((words for least, words in marks if share >= least), "almost done")


def offers(world: World, viewer: Entity, other: Entity) -> list[str]:
    return ["attack"] if viewer is not other and not may_harm(world, viewer, other) else []
