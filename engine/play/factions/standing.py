"""What each faction thinks of someone, and which of them they belong to."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.play.factions.contest import push
from engine.play.factions.definition import Faction, Rank
from engine.world.entity import Component, Entity
from engine.world.events import Event
from engine.world.world import World

LEAST, MOST = -100, 1000


@dataclass(slots=True)
class Allegiance(Component):
    """What factions think of a player, and the one they belong to."""

    standing: dict[str, int] = field(default_factory=dict)
    """Faction id to what they think, from -100 to 1000."""
    member: str = ""
    """The id of the faction they belong to, if any."""


@dataclass(frozen=True, slots=True, kw_only=True)
class StandingChanged(Event):
    """A faction thinks better or worse of someone, or took them in, or let them go."""

    kind = "standing_changed"
    faction: str
    name: str
    how: str
    """One of better, worse, joined, risen, fallen and left."""
    standing: int
    rank: str = ""
    """What they are called there, if they belong to it."""


def factions(world: World) -> dict[str, Faction]:
    """Every faction, in the order they are listed."""
    found = world.content.all(Faction).items()
    return dict(sorted(found, key=lambda each: (each[1].order, each[0])))


def standing_of(who: Entity, faction: str) -> int:
    """What a faction thinks of someone. It starts at 0."""
    held = who.get(Allegiance)
    return held.standing.get(faction, 0) if held else 0


def faction_of(world: World, who: Entity) -> Faction | None:
    """The faction someone belongs to."""
    held = who.get(Allegiance)
    return world.content.find(Faction, held.member) if held and held.member else None


def rank_in(faction: Faction, standing: int) -> int:
    """How many ranks up this much standing comes to, counting the first as 1."""
    return max(1, sum(rank.at <= standing for rank in faction.ranks))


def rank_of(world: World, who: Entity) -> Rank | None:
    """What someone is in the faction they belong to."""
    faction = faction_of(world, who)
    if faction is None:
        return None
    return faction.ranks[rank_in(faction, standing_of(who, faction.id)) - 1]


def please(world: World, who: Entity, faction: Faction, by: int) -> None:
    """Have a faction think better of someone, or worse. Its rivals take it the other way."""
    _shift(world, who, faction, by)
    if by > 0:
        push(world, faction, by)
        for ref, percent in faction.rivals.items():
            rival = world.content.find(Faction, ref)
            if rival and (less := by * percent // 100):
                _shift(world, who, rival, -less)


def _shift(world: World, who: Entity, faction: Faction, by: int) -> None:
    held = who.need(Allegiance)
    before = held.standing.get(faction.id, 0)
    after = held.standing[faction.id] = max(LEAST, min(MOST, before + by))
    if after == before:
        return
    _tell(world, who, faction, "better" if after > before else "worse")
    if held.member == faction.id:
        was, now = rank_in(faction, before), rank_in(faction, after)
        if was != now:
            _tell(world, who, faction, "risen" if now > was else "fallen")


def join(world: World, who: Entity, faction: Faction) -> None:
    """Take someone in. They leave whatever they belonged to before."""
    held = who.need(Allegiance)
    if held.member == faction.id:
        return
    leave(world, who)
    held.member = faction.id
    _tell(world, who, faction, "joined")


def leave(world: World, who: Entity) -> None:
    """Have someone leave their faction, which then thinks half as much of them."""
    held, faction = who.get(Allegiance), faction_of(world, who)
    if held is None or faction is None:
        return
    held.member = ""
    before = standing_of(who, faction.id)
    held.standing[faction.id] = min(before, before // 2)
    _tell(world, who, faction, "left")


def _tell(world: World, who: Entity, faction: Faction, how: str) -> None:
    rank = rank_of(world, who)
    mine = faction_of(world, who) is faction
    world.emit(
        StandingChanged(
            actor=who.id,
            to=(who.id,),
            faction=faction.id,
            name=faction.name,
            how=how,
            standing=standing_of(who, faction.id),
            rank=rank.name if rank and mine else "",
        )
    )
