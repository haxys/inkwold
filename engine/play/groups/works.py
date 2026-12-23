"""How lasting groups work towards a project: what they hand in, and what they do."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from engine.content.definitions import Item, Npc, Room
from engine.content.rules import Condition, GroupKind, RuleContext
from engine.play.carrying import leaning_on
from engine.play.counting import place_name, several
from engine.play.groups.bank import note, place_of
from engine.play.groups.project import Project, ProjectAsk, ProjectRef
from engine.play.groups.roll import MEMBER, Group, group_id, groups, members
from engine.play.groups.teller import Teller, how_many
from engine.play.mail.commands import check_can_pay
from engine.play.panels import Row
from engine.play.parsing.commands import Command, Refused, Turn, command
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import Slot, choice_slot
from engine.play.sheets import Section, show_sheet
from engine.text import Line, capital, link, strong, text
from engine.world.entity import Entity
from engine.world.events import Event
from engine.world.world import World

# --- Where a group has got to -----------------------------------------------------------------


def under_way(world: World, group: Group) -> Project | None:
    """What a group is working towards, if it still exists."""
    return world.content.find(Project, group.project or None)


def so_far(group: Group, project: Project, index: int) -> int:
    return min(project.asks[index].amount, group.progress.get(f"{project.id}/{index}", 0))


def open_to(world: World, group: Group) -> list[Project]:
    """What a group could take on, or is working towards."""
    every = sorted(world.content.all(Project).values(), key=lambda p: (p.order, p.id))
    done = group.finished
    return [p for p in every if p.id not in done and (p.after is None or p.after in done)]


def advance(world: World, group: Group, project: Project, index: int, by: int) -> None:
    """Count some of what a project asks for, and see whether that was the last of it."""
    ask, before = project.asks[index], so_far(group, project, index)
    now = min(ask.amount, before + by)
    group.progress[f"{project.id}/{index}"] = now
    if before == ask.amount:
        return
    if now == ask.amount:
        _tell(world, group, project, f"That is all of it: {describe(world, ask)}")
    if all(so_far(group, project, i) >= each.amount for i, each in enumerate(project.asks)):
        _finish(world, group, project)


def _finish(world: World, group: Group, project: Project) -> None:
    group.finished.append(project.id)
    group.project = ""
    for key in [key for key in group.progress if key.rpartition("/")[0] == project.id]:
        del group.progress[key]
    _tell(world, group, project, f"Finished. {project.done} {project.brings}".strip())


def _tell(world: World, group: Group, project: Project, words: str) -> None:
    for who in members(world, group, awake=True):
        world.show(who, Line("project", [strong(project.name), text(f": {words}")], "notice"))


def count(world: World, event: Event) -> None:
    """Count what members do towards what their group is working on."""
    busy = {id: group for id, group in groups(world).items() if group.project}
    if not busy:
        return
    for goal in world.game.rules.goals.values():
        if goal.event is None or goal.counts is None or not isinstance(event, goal.event):
            continue
        seen: set[tuple[str, str]] = set()
        for who, what, amount in goal.counts(world, event):
            for id, group in busy.items():
                # Something that several members did together was still only done once.
                if who in group.ranks and (id, what) not in seen:
                    seen.add((id, what))
                    _credit(world, group, goal.name, goal.needs[0], what, amount)


def _credit(world: World, group: Group, goal: str, about: str, what: str, amount: int) -> None:
    project = under_way(world, group)
    for index, ask in enumerate(project.asks if project else ()):
        if project and ask.goal == goal and getattr(ask, about) == what and group.project:
            advance(world, group, project, index, amount)


# --- In words ---------------------------------------------------------------------------------


def describe(world: World, ask: ProjectAsk) -> str:
    """What is asked for, as a sentence."""
    content, goal = world.content, world.game.rules.goals.get(ask.goal or "")
    if ask.money:
        return f"{world.game.money.say(ask.money) if world.game.money else ask.money}."
    if goal is None:
        return f"{capital(several(world.content.find(Item, ask.item), ask.count))}."
    about = goal.needs[0]
    if about == "room":
        return goal.says.replace("{what}", place_name(content.find(Room, ask.room)))
    thing = content.find(Npc, ask.npc) if about == "npc" else content.find(Item, ask.item)
    return goal.says.replace("{what}", several(thing, ask.count))


def fame(world: World, group: Group) -> str:
    """What a group is known for, to follow its name: the last thing it finished that says so."""
    for ref in reversed(group.finished):
        project = world.content.find(Project, ref)
        if project and project.fame:
            return f", who {project.fame}"
    return ""


def lend(world: World, who: Entity, number: str) -> float:
    """What the finished projects of someone's groups add to a number."""
    total = 0.0
    for group in groups(world).values():
        if group.finished and who.id in group.ranks:
            for ref in group.finished:
                project = world.content.find(Project, ref)
                total += project.lends.get(number, 0) if project else 0
    return total


class ProjectDone(Condition):
    """A group that the player belongs to has finished a project."""

    project: ProjectRef
    """Which one."""

    def test(self, ctx: RuleContext) -> bool:
        who = ctx.actor
        return who is not None and any(
            self.project in group.finished and who.id in group.ranks
            for group in groups(ctx.world).values()
        )


# --- What members type ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Foreman:
    """The commands for the projects of one kind of group."""

    kind: GroupKind

    @property
    def _teller(self) -> Teller:
        return Teller(self.kind)

    def _names(self, reader: Reader) -> dict[str, tuple[str, ...]]:
        group = groups(reader.world).get(group_id(reader.world, reader.player, self.kind.name))
        return {p.id: (p.name,) for p in open_to(reader.world, group)} if group else {}

    def slot(self) -> Slot:
        name = self.kind.name
        return choice_slot(
            f"{name}_project",
            "a project",
            self._names,
            f"There's no project called “{{}}”. “{name.capitalize()} projects” lists them.",
        )

    def commands(self) -> list[Command]:
        name = self.kind.name
        return [
            command(
                f"{name} projects",
                help=f"See what your {name} is working towards, and what else it could be.",
                verbs=[f"{name} goals", f"{name} works"],
                group="People",
                details=f"The leader and officers choose with “{name} project”. Everyone can help, "
                f"by doing what it asks for or with “{name} give”.",
            )(self.show),
            command(
                f"{name} project",
                f"{{project:{name}_project}}",
                help=f"Choose what your {name} works towards.",
                group="People",
                details="What you have done towards another isn't lost if you change.",
            )(self.choose),
            command(
                f"{name} give",
                "{sum:sum}",
                "all {all:held}",
                "{number:number} {item:held}",
                "{item:held}",
                help=f"Give money or things towards what your {name} is working on.",
                verbs=[f"{name} contribute"],
                group="People",
                details="You can't have it back. Nobody can give more than is needed.",
            )(self.give),
        ]

    def show(self, turn: Turn) -> None:
        world, (_, group) = turn.world, self._teller.mine(turn)
        now = under_way(world, group)
        sections = [
            self._section(turn, group, project, now is project)
            for project in open_to(world, group)
            if now is None or now is project or self._may_choose(group, turn.player)
        ]
        sections.sort(key=lambda section: section.note != "You are working on this now.")
        done = [p for ref in group.finished if (p := world.content.find(Project, ref))]
        if done:
            rows = tuple(Row(p.name, (text(p.brings or "Finished."),)) for p in done)
            sections.append(Section("Finished", rows))
        title = f"What {group.title} is working towards"
        show_sheet(world, turn.player, title, sections, f"{self.kind.name} projects")

    def _section(self, turn: Turn, group: Group, project: Project, now: bool) -> Section:
        rows = [Row("", (text(project.summary),))]
        for index, ask in enumerate(project.asks):
            have = so_far(group, project, index)
            words = text(f"{describe(turn.world, ask)} {have} of {ask.amount}.")
            rows.append(Row("", (words,), have / ask.amount))
        if project.brings:
            rows.append(Row("When it is done", (text(project.brings),)))
        if not now and self._may_choose(group, turn.player):
            way = link("Work on this", f"{self.kind.name} project {project.name}")
            rows.append(Row("", (way,)))
        return Section(project.name, tuple(rows), "You are working on this now." if now else "")

    def _may_choose(self, group: Group, who: Entity) -> bool:
        return group.ranks[who.id] != MEMBER

    def choose(self, turn: Turn) -> None:
        world, (_, group) = turn.world, self._teller.mine(turn)
        project = world.content.need(Project, turn.text("project"))
        if not self._may_choose(group, turn.player):
            raise Refused("Its leader and officers choose that. You could suggest it to them.")
        if group.project == project.id:
            raise Refused("You are working on that already.")
        group.project = project.id
        _tell(world, group, project, f"{world.name(turn.player)} has set you all to work on this.")
        note(world, group, turn.player, f"chose {project.name}")

    def give(self, turn: Turn) -> None:
        world, player, (id, group) = turn.world, turn.player, self._teller.mine(turn)
        project = under_way(world, group)
        if project is None:
            raise Refused(f"You aren't working towards anything. See “{self.kind.name} projects”.")
        self._teller.check_here(turn)
        if turn.has("sum"):
            index, amount = self._pay(turn, group, project)
            said = world.game.money.say(amount) if world.game.money else str(amount)
        else:
            index, items = self._hand_in(turn, id, group, project)
            amount, said = len(items), how_many(world, items)
            for item in items:
                world.destroy(item)
        turn.tell(f"You give {said} towards {project.name}.")
        note(world, group, player, f"gave {said} towards {project.name}")
        advance(world, group, project, index, amount)

    def _wants(self, group: Group, project: Project) -> Iterator[tuple[int, ProjectAsk, int]]:
        """What can still be handed in: which ask it is, and how many more it needs."""
        for index, ask in enumerate(project.asks):
            left = ask.amount - so_far(group, project, index)
            if ask.goal is None and left:
                yield index, ask, left

    def _pay(self, turn: Turn, group: Group, project: Project) -> tuple[int, int]:
        for index, ask, left in self._wants(group, project):
            if ask.money and turn.world.game.money:
                amount = min(left, turn.number("sum"))
                check_can_pay(turn.world, turn.player, amount)
                turn.world.game.money.give(turn.player, -amount)
                return index, amount
        raise Refused(f"{project.name} needs no more money.")

    def _hand_in(
        self, turn: Turn, id: str, group: Group, project: Project
    ) -> tuple[int, list[Entity]]:
        world, player = turn.world, turn.player
        like = turn.entity("all" if turn.has("all") else "item")
        if world.is_worn(like):
            raise Refused("Take it off first.")
        for index, ask, left in self._wants(group, project):
            if ask.item == like.proto:
                items = self._teller.several(turn, like, self._teller.loose(world, player))[:left]
                for item in items:
                    refused = world.game.refusal("drop", world, player, item, place_of(id))
                    if reason := refused or leaning_on(world, player, item):
                        raise Refused(reason)
                return index, items
        raise Refused(f"{project.name} has no use for {world.label(like)}.")
