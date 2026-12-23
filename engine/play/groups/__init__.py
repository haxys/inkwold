"""Groups: players who belong together, for an evening or for good.

A game says which kinds there are with ``Game.allow_groups``. Each kind gets its own commands, and
without any there are no words for them.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from engine.content.rules import GroupKind
from engine.play.groups.commands import Desk, notice_line, part
from engine.play.groups.events import GroupChanged, narrate
from engine.play.groups.project import PROJECT
from engine.play.groups.roll import (
    ASKED_FOR,
    Group,
    Groups,
    companions,
    end,
    group_of,
    groups,
    members,
)
from engine.play.groups.rules import InGroup, MarkGroup, Together
from engine.play.groups.teller import Teller
from engine.play.groups.works import Foreman, ProjectDone, count, fame, lend
from engine.play.numbers import level, most
from engine.play.panels import Panel, Row
from engine.text import text
from engine.world.components import Presence
from engine.world.entity import Entity
from engine.world.events import Arrived, Event
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

LAPSES_AFTER = 600
"""How many ticks someone can be away before a group for the evening goes on without them."""


def _tidy(world: World) -> None:
    """Let those who have gone home go, and end groups that nobody joined."""
    for id, group in list(groups(world).items()):
        kind = world.game.rules.groups.get(group.kind)
        if kind is None or kind.lasting:
            continue
        for who in members(world, group):
            presence = who.need(Presence)
            if not presence.online and world.tick - presence.since >= LAPSES_AFTER:
                part(world, id, group, who, "lapsed")
            if id not in groups(world):
                break
        open_still = any(world.tick - asked < ASKED_FOR for asked in group.asked.values())
        if len(group.ranks) < 2 and not open_still:
            end(world, id)


def _farewell(world: World, who: Entity) -> None:
    for id, group in list(groups(world).items()):
        if who.id in group.ranks:
            part(world, id, group, who, "left")


def _greet(world: World, event: Arrived) -> None:
    """Show someone who has just connected what the leaders of their groups want them to know."""
    who = world.get(event.actor)
    for group in groups(world).values():
        if who and group.notice and who.id in group.ranks:
            world.show(who, notice_line(group))


def _belonging(world: World, viewer: Entity, target: Entity) -> str:
    """What lasting group someone belongs to, for whoever looks at them."""
    mine = [group for group in groups(world).values() if target.id in group.ranks]
    lasting = [f"{group.name}{fame(world, group)}" for group in mine if group.name]
    return f"They belong to {' and '.join(lasting)}." if lasting else ""


def _panel(kind: GroupKind) -> Panel:
    def rows(world: World, player: Entity) -> list[Row]:
        group = group_of(world, player, kind.name)
        others = members(world, group, awake=True) if group else []
        return [_row(world, player, who) for who in others if who is not player]

    def _row(world: World, player: Entity, who: Entity) -> Row:
        where = "with you" if who.place == player.place else world.name(who.place or "")
        full = most(world, who, kind.gauge) if kind.gauge else 0
        gauge = level(world, who, kind.gauge) / full if full else None
        return Row(world.name(who), (text(where),), gauge)

    return Panel(kind.name, kind.name.capitalize(), rows, order=8)


def _offers(world: World, viewer: Entity, other: Entity) -> list[str]:
    """Asking someone along for the evening is worth a button. Lasting groups can be typed."""
    if other.kind != "player" or other is viewer:
        return []
    kinds = [kind.name for kind in world.game.rules.groups.values() if not kind.lasting]
    return [f"{kind} invite" for kind in kinds if not group_of(world, other, kind)]


def _allow_projects(game: Game, kind: GroupKind) -> None:
    if "project_done" not in game.rules.conditions:
        game.add_content_type(PROJECT)
        game.add_condition("project_done", ProjectDone)
        game.add_lender(lend)
        game.on(Event, count)
        game.add_mechanic("projects", "A lasting group can work towards something together.")
    foreman = Foreman(kind)
    game.add_slot(foreman.slot())
    for each in foreman.commands():
        game.add_command(each)


def install(game: Game, kinds: Iterable[GroupKind]) -> None:
    kinds = tuple(kinds)
    for kind in kinds:
        if kind.bank and not (kind.lasting and game.vocabulary.commands.get("mail")):
            raise ValueError(f"a {kind.name} needs to last, and allow_mail first, to have a bank")
        if kind.projects and not kind.bank:
            raise ValueError(f"a {kind.name} needs a bank to have projects")
    game.add_component("groups", Groups)
    game.add_event(GroupChanged, narrate)
    for kind in kinds:
        game.rules.groups[kind.name] = kind
        desk = Desk(kind)
        game.add_slot(desk.slot())
        for each in desk.commands():
            game.add_command(each)
        if not kind.lasting:
            game.add_panel(_panel(kind))
        if kind.bank:
            teller = Teller(kind)
            game.add_slot(teller.slot())
            for each in teller.commands():
                game.add_command(each)
            game.add_mechanic("group bank", "A lasting group can keep money and things together.")
        if kind.projects:
            _allow_projects(game, kind)
    game.add_condition("together", Together)
    game.add_condition("in_group", InGroup)
    game.add_effect("mark_group", MarkGroup)
    game.add_describer(_belonging)
    game.add_offers(_offers)
    game.on(Arrived, _greet)
    game.on_farewell(_farewell)
    game.add_system("groups", _tidy, every=30)
    game.add_mechanic("groups", "Players can band together, for an evening or for good.")


__all__ = ["Group", "GroupChanged", "GroupKind", "Groups", "companions", "group_of", "members"]
