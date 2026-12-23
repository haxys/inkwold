"""Who belongs together: the roll of every group there is."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from engine.play.groups.bank import hand_back
from engine.world.components import Presence
from engine.world.entity import Component, Entity, Scalar
from engine.world.world import World

LEADER, OFFICER, MEMBER = "leader", "officer", "member"
ASKED_FOR = 300
"""How many ticks an invitation stays open."""


@dataclass(slots=True)
class Group:
    """Some players who belong together."""

    kind: str
    name: str = ""
    """What it calls itself, if it lasts."""
    ranks: dict[str, str] = field(default_factory=dict)
    """Player id to rank, whoever joined first being first."""
    asked: dict[str, int] = field(default_factory=dict)
    """Player id to the tick they were asked to join."""
    notice: str = ""
    """What its leaders want everyone in it to read."""
    money: int = 0
    """What is in its bank. The things there are in a place of their own."""
    open: bool = False
    """Whether everyone in it may take things out of the bank, and not only its officers."""
    log: list[str] = field(default_factory=list)
    """Who has moved what, oldest first."""
    project: str = ""
    """What they are working towards."""
    progress: dict[str, int] = field(default_factory=dict)
    """How much there is of each thing a project asks for, by the project and its place there."""
    finished: list[str] = field(default_factory=list)
    """The projects they have finished."""
    flags: dict[str, Scalar] = field(default_factory=dict)
    """What rules have noted about it."""

    @property
    def title(self) -> str:
        """What to call it in a sentence."""
        return self.name or f"the {self.kind}"

    @property
    def leader(self) -> str:
        return next((id for id, rank in self.ranks.items() if rank == LEADER), "")

    def leader_without(self, who: str) -> str:
        """Who would lead if someone weren't in it: the leader, an officer, or the longest in it."""
        for rank in (LEADER, OFFICER, MEMBER):
            for id, held in self.ranks.items():
                if held == rank and id != who:
                    return id
        return ""

    def may_invite(self, who: str, lasting: bool) -> bool:
        """Whether someone may bring others in. In a group for an evening, anyone may."""
        return who in self.ranks and (not lasting or self.ranks[who] != MEMBER)


@dataclass(slots=True)
class Groups(Component):
    """Every group in the world."""

    all: dict[str, Group] = field(default_factory=dict)
    made: int = 0
    """How many there have ever been, which numbers the next."""


def groups(world: World, kind: str = "") -> dict[str, Group]:
    """Every group, or every one of a kind, by id."""
    every = world.part(Groups).all
    return {id: group for id, group in every.items() if group.kind == kind} if kind else every


def group_id(world: World, who: Entity, kind: str) -> str:
    """The id of the group of a kind that someone is in, or nothing."""
    return next((id for id, group in groups(world, kind).items() if who.id in group.ranks), "")


def group_of(world: World, who: Entity, kind: str) -> Group | None:
    """The group of a kind that someone is in."""
    return groups(world).get(group_id(world, who, kind))


def members(world: World, group: Group, awake: bool = False) -> list[Entity]:
    """Everyone in a group, or only those who are connected."""
    everyone = [who for id in group.ranks if (who := world.get(id))]
    return [who for who in everyone if is_awake(who)] if awake else everyone


def is_awake(who: Entity) -> bool:
    presence = who.get(Presence)
    return presence is not None and presence.online


def companions(world: World, who: Entity) -> list[Entity]:
    """The other players here who are in this together with someone for the evening."""
    kinds = [kind.name for kind in world.game.rules.groups.values() if not kind.lasting]
    fellows = {id for kind in kinds if (group := group_of(world, who, kind)) for id in group.ranks}
    return [e for e in world.around(who) if e.id in fellows and e is not who]


# --- Changing it ------------------------------------------------------------------------------


def found(world: World, who: Entity, kind: str, name: str = "") -> str:
    """Start a group with one person in it, who leads it. Returns its id."""
    roll = world.part(Groups)
    roll.made += 1
    id = f"{kind}/{roll.made}"
    roll.all[id] = Group(kind, name, {who.id: LEADER})
    return id


def admit(group: Group, who: Entity) -> None:
    group.asked.pop(who.id, None)
    group.ranks[who.id] = MEMBER


def release(world: World, id: str, who: str) -> bool:
    """Take someone off the roll, and find another leader if need be.

    Returns whether the group goes on. A lasting one does until nobody is left in it.
    """
    group = groups(world)[id]
    led = group.ranks.pop(who, "") == LEADER
    if len(group.ranks) < (1 if world.game.rules.groups[group.kind].lasting else 2):
        end(world, id, world.get(who))
        return False
    if led:
        promote(group, group.leader_without(who))
    return True


def promote(group: Group, who: str) -> None:
    """Have someone lead, and whoever did until now be an officer."""
    if group.leader:
        group.ranks[group.leader] = OFFICER
    group.ranks[who] = LEADER


def end(world: World, id: str, last: Entity | None = None) -> None:
    """Strike a group off the roll. What it kept together is sent to the last one in it."""
    if group := groups(world).pop(id, None):
        hand_back(world, id, group, last)


def invitations(world: World, who: Entity, kind: str) -> Iterator[str]:
    """The ids of the groups that have asked someone to join, lately enough to still mean it."""
    for id, group in groups(world, kind).items():
        if world.tick - group.asked.get(who.id, -ASKED_FOR) < ASKED_FOR:
            yield id
