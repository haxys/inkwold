"""What players type to form a group and look after it. Each kind of group has its own."""

from __future__ import annotations

import re
from dataclasses import dataclass

from engine.content.rules import GroupKind
from engine.play.groups.events import changed
from engine.play.groups.roll import (
    LEADER,
    MEMBER,
    OFFICER,
    Group,
    admit,
    end,
    found,
    group_id,
    groups,
    invitations,
    is_awake,
    members,
    release,
)
from engine.play.panels import Row
from engine.play.parsing.commands import Command, Refused, Turn, command
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import Slot, choice_slot
from engine.play.sheets import Section, show_sheet
from engine.play.social import MAX_SPEECH, check_may_speak, to_message
from engine.text import Line, article, capital, link, speech, text
from engine.world.entity import Entity
from engine.world.world import World

NAME = re.compile(r"[A-Za-z][A-Za-z' -]{1,28}[A-Za-z]")
MAX_NOTICE = 300


@dataclass(frozen=True, slots=True)
class Desk:
    """The commands for one kind of group."""

    kind: GroupKind

    # --- What the commands stand on -----------------------------------------------------------

    def _mine(self, turn: Turn) -> tuple[str, Group]:
        """The group they are in. Without one, they are told how to be."""
        id = group_id(turn.world, turn.player, self.kind.name)
        if not id:
            raise Refused(f"You aren't in {article(self.kind.name)}. {self._how_to_begin}")
        return id, groups(turn.world)[id]

    @property
    def _how_to_begin(self) -> str:
        name = self.kind.name
        if self.kind.lasting:
            return f"Start one with “{name} found” and a name for it, or wait to be asked."
        return f"Ask someone into one with “{name} invite” and their name."

    def _needs(self, turn: Turn, *ranks: str) -> tuple[str, Group]:
        id, group = self._mine(turn)
        if group.ranks[turn.player.id] not in ranks:
            who = "its leader" if ranks == (LEADER,) else "its leader and officers"
            raise Refused(f"That is for {who} to do.")
        return id, group

    def _choices(self, reader: Reader) -> dict[str, tuple[str, ...]]:
        id = group_id(reader.world, reader.player, self.kind.name)
        everyone = members(reader.world, groups(reader.world)[id]) if id else []
        return {who.id: (reader.world.name(who),) for who in everyone if who is not reader.player}

    def slot(self) -> Slot:
        name = self.kind.name
        return choice_slot(
            f"{name}_member",
            f"someone else in your {name}",
            self._choices,
            f"There's nobody called “{{}}” in your {name}.",
        )

    # --- The commands -------------------------------------------------------------------------

    def commands(self) -> list[Command]:
        name, who = self.kind.name, f"{{who:{self.kind.name}_member}}"
        both = [
            command(
                name,
                help=f"See who is in your {name}, or who has asked you to join theirs.",
                group="People",
            )(self.show),
            command(
                f"{name} invite",
                "{who:anyone}",
                help=f"Ask someone who is awake to join your {name}.",
                verbs=[f"{name} ask", f"{name} add", f"invite to {name}"],
                group="People",
                details=""
                if self.kind.lasting
                else f"If you aren't in {article(name)}, this "
                "starts one. Quests that say so move on for everyone in it who is there.",
            )(self.invite),
            command(
                f"{name} join",
                "",
                "{who:anyone}",
                help=f"Join {article(name)} that has asked you.",
                verbs=[f"join {name}", f"{name} accept"],
                group="People",
            )(self.join),
            command(
                f"{name} leave",
                help=f"Leave your {name}.",
                verbs=[f"leave {name}", f"{name} quit"],
                group="People",
            )(self.leave),
            command(
                f"{name} say",
                "{words:words}",
                help=f"Speak to everyone in your {name} who is awake, wherever they are.",
                verbs=[f"{name} tell", f"tell {name}", *filter(None, [self.kind.short])],
                group="People",
                examples=[f"{name} say Hello, everyone."],
            )(self.say),
            command(
                f"{name} remove",
                who,
                help=f"Put someone out of your {name}.",
                verbs=[f"{name} kick"],
                group="People",
            )(self.remove),
            command(
                f"{name} lead",
                who,
                help=f"Have someone else lead your {name}.",
                verbs=[f"{name} leader"],
                group="People",
            )(self.lead),
        ]
        return both + (self._lasting(name, who) if self.kind.lasting else [])

    def _lasting(self, name: str, who: str) -> list[Command]:
        return [
            command(
                f"{name} found",
                "{words:words}",
                help=f"Start {article(name)} that lasts, with a name of its own.",
                verbs=[f"found {name}", f"{name} create", f"{name} start"],
                group="People",
            )(self.found),
            command(
                f"{name} officer",
                who,
                help=f"Let someone ask others into your {name}, or no longer.",
                verbs=[f"{name} promote", f"{name} demote"],
                group="People",
                details="Officers can also put people out, and change the notice. Saying it again "
                "makes them an ordinary member.",
            )(self.officer),
            command(
                f"{name} notice",
                "{words:words}",
                help=f"Leave word for everyone in your {name}. They see it when they arrive.",
                group="People",
            )(self.notice),
            command(
                f"{name} disband",
                "{words:words}",
                help=f"End your {name} for good. Give its name, to be sure.",
                group="People",
            )(self.disband),
        ]

    def show(self, turn: Turn) -> None:
        world, player, name = turn.world, turn.player, self.kind.name
        asked = [groups(world)[id] for id in invitations(world, player, name)]
        id = group_id(world, player, name)
        if not id:
            for group in asked:
                turn.show(self._asked(world, group))
            if not asked:
                turn.tell(f"You aren't in {article(name)}. {self._how_to_begin}")
            return
        group = groups(world)[id]
        rows = tuple(self._row(world, group, who) for who in members(world, group))
        sections = [Section("", rows, group.notice)]
        if self.kind.bank:
            sections.append(Section("", (Row("", (link("See its bank", f"{name} bank"),)),)))
        show_sheet(world, player, capital(group.title), sections, name)

    def _row(self, world: World, group: Group, who: Entity) -> Row:
        rank = group.ranks[who.id]
        doing = f"in {world.name(who.place or '')}" if is_awake(who) else "away"
        lead = f"{capital(rank)}, " if rank != MEMBER else ""
        return Row(world.name(who), (text(f"{lead}{doing}." if lead else f"{capital(doing)}."),))

    def _asked(self, world: World, group: Group) -> Line:
        by = world.name(group.leader)
        words = text(f"{by} leads {group.title}, which has asked you to join. ")
        return Line("told", [words, link("Join", f"{self.kind.name} join {by}")])

    def found(self, turn: Turn) -> None:
        world, player, name = turn.world, turn.player, " ".join(turn.text("words").split())
        if group_id(world, player, self.kind.name):
            raise Refused(f"You are in {article(self.kind.name)} already. Leave it first.")
        if not NAME.fullmatch(name):
            raise Refused("Its name can be 3 to 30 letters, with spaces between words.")
        if any(g.name.casefold() == name.casefold() for g in groups(world).values()):
            raise Refused(f"There is {article(self.kind.name)} called {name} already.")
        id = found(world, player, self.kind.name, name)
        changed(world, id, groups(world)[id], "founded", player)

    def invite(self, turn: Turn) -> None:
        world, player, who = turn.world, turn.player, turn.entity("who")
        check_may_speak(turn)
        kind, id = self.kind, group_id(world, player, self.kind.name)
        if not id and kind.lasting:
            self._mine(turn)
        if group_id(world, who, kind.name):
            raise Refused(f"{world.name(who)} is in {article(kind.name)} already.")
        id = id or found(world, player, kind.name)
        group = groups(world)[id]
        if not group.may_invite(player.id, kind.lasting):
            raise Refused("That is for its leader and officers to do.")
        if len(group.ranks) >= kind.most:
            raise Refused(f"There are {kind.most} of you, which is as many as there can be.")
        if id in invitations(world, who, kind.name):
            raise Refused(f"{world.name(who)} has been asked already. Give them a moment.")
        group.asked[who.id] = world.tick
        changed(world, id, group, "asked", player, who.id)
        ways = link(f"Join {group.title}", f"{kind.name} join {world.name(player)}")
        world.show(who, Line("told", [ways, text(", or do nothing.")], "notice"))

    def join(self, turn: Turn) -> None:
        world, player, name = turn.world, turn.player, self.kind.name
        if group_id(world, player, name):
            raise Refused(f"You are in {article(name)} already. Leave it first.")
        asked = list(invitations(world, player, name))
        if turn.has("who"):
            asked = [id for id in asked if turn.entity("who").id in groups(world)[id].ranks]
        if not asked:
            raise Refused(f"Nobody has asked you to join {article(name)}, or it was a while ago.")
        if len(asked) > 1:
            for id in asked:
                turn.show(self._asked(world, groups(world)[id]))
            return
        group = groups(world)[asked[0]]
        if len(group.ranks) >= self.kind.most:
            raise Refused("There is no room for one more.")
        for each in groups(world, name).values():
            each.asked.pop(player.id, None)
        admit(group, player)
        changed(world, asked[0], group, "joined", player)

    def leave(self, turn: Turn) -> None:
        id, group = self._mine(turn)
        part(turn.world, id, group, turn.player, "left")

    def remove(self, turn: Turn) -> None:
        id, group = self._needs(turn, LEADER, OFFICER)
        who = turn.text("who")
        if group.ranks[who] == LEADER or group.ranks[turn.player.id] == group.ranks[who]:
            raise Refused(f"That is for {turn.world.name(group.leader)} to do.")
        changed(turn.world, id, group, "removed", turn.player, who)
        _close(turn.world, id, group, who)

    def lead(self, turn: Turn) -> None:
        id, group = self._needs(turn, LEADER)
        who = turn.text("who")
        group.ranks[turn.player.id] = OFFICER if self.kind.lasting else MEMBER
        group.ranks[who] = LEADER
        changed(turn.world, id, group, "led", turn.player, who)

    def officer(self, turn: Turn) -> None:
        id, group = self._needs(turn, LEADER)
        who = turn.text("who")
        rank = group.ranks[who] = MEMBER if group.ranks[who] == OFFICER else OFFICER
        changed(turn.world, id, group, rank, turn.player, who)

    def say(self, turn: Turn) -> None:
        check_may_speak(turn)
        world, player, (_, group) = turn.world, turn.player, self._mine(turn)
        words = turn.text("words")[:MAX_SPEECH]
        for reader in members(world, group, awake=True):
            who = text("You") if reader is player else to_message(world, player)
            verb = " say to " if reader is player else " says to "
            spans = [who, text(f"{verb}{group.title}: "), speech(words)]
            world.show(reader, Line("message", spans, "speech", {"actor": player.id}))

    def notice(self, turn: Turn) -> None:
        check_may_speak(turn)
        _, group = self._needs(turn, LEADER, OFFICER)
        group.notice = turn.text("words")[:MAX_NOTICE]
        for reader in members(turn.world, group, awake=True):
            turn.world.show(reader, notice_line(group))

    def disband(self, turn: Turn) -> None:
        id, group = self._needs(turn, LEADER)
        if turn.text("words").strip().casefold() != group.name.casefold():
            raise Refused(f"To end it for good, type “{self.kind.name} disband {group.name}”.")
        changed(turn.world, id, group, "ended", turn.player)
        end(turn.world, id, turn.player)


def notice_line(group: Group) -> Line:
    return Line("told", [text(f"{capital(group.title)}: {group.notice}")], "notice")


def part(world: World, id: str, group: Group, who: Entity, how: str) -> None:
    """Someone goes their own way, and the others are told."""
    changed(world, id, group, how, who)
    _close(world, id, group, who.id)


def _close(world: World, id: str, group: Group, gone: str) -> None:
    """Take someone off the roll, and say so if that changes more than who is on it."""
    leader = group.leader
    if not release(world, id, gone):
        changed(world, id, group, "ended")
    elif group.leader != leader:
        changed(world, id, group, "led", other=group.leader)
