"""What players type to use the bank of a lasting group."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from engine.content.definitions import Room
from engine.content.rules import GroupKind
from engine.play.carrying import leaning_on, room_for
from engine.play.groups.bank import alike, kept, note, place_of
from engine.play.groups.roll import LEADER, MEMBER, Group, group_id, groups
from engine.play.mail.commands import check_can_pay
from engine.play.panels import Row
from engine.play.parsing.commands import Command, Refused, Turn, command
from engine.play.parsing.reader import Reader
from engine.play.parsing.slots import Slot, choice_slot
from engine.play.sheets import Section, show_sheet
from engine.text import Span, article, capital, link, listing, pluralise, text
from engine.world.entity import Entity
from engine.world.world import World

LATELY = 10
"""How many entries of the list the sheet shows."""


@dataclass(frozen=True, slots=True)
class Teller:
    """The commands for the bank of one kind of group."""

    kind: GroupKind

    # --- What the commands stand on -----------------------------------------------------------

    def mine(self, turn: Turn) -> tuple[str, Group]:
        name = self.kind.name
        id = group_id(turn.world, turn.player, name)
        if not id:
            raise Refused(f"You aren't in {article(name)}, so you share no bank.")
        return id, groups(turn.world)[id]

    def check_here(self, turn: Turn) -> None:
        """Stop here, and say where to go, unless the bank can be used where they are."""
        tag, room = self.kind.bank_at, turn.world.place(turn.here)
        if not tag or (room and tag in room.tags):
            return
        rooms = turn.world.content.all(Room).values()
        where = listing([each.name for each in rooms if tag in each.tags], "or")
        raise Refused(f"To use the bank, go to {where}.")

    def _may_take(self, group: Group, who: Entity) -> bool:
        return group.open or group.ranks[who.id] != MEMBER

    def _check_may_take(self, group: Group, who: Entity) -> None:
        if not self._may_take(group, who):
            raise Refused(
                "Only its leader and officers can take things out. The leader can change that with "
                f"“{self.kind.name} bank open”."
            )

    def _things(self, reader: Reader) -> dict[str, tuple[str, ...]]:
        """One of each kind of thing in the bank, by the names it goes by."""
        id, world = group_id(reader.world, reader.player, self.kind.name), reader.world
        found: dict[str, tuple[str, ...]] = {}
        for same in alike(kept(world, id)).values() if id else ():
            kind, name = world.item(same[0]), world.name(same[0])
            found[same[0].id] = (name, pluralise(name), *(kind.nouns if kind else ()))
        return found

    def slot(self) -> Slot:
        name = self.kind.name
        return choice_slot(
            f"{name}_kept",
            f"something in your {name}'s bank",
            self._things,
            f"There's no “{{}}” in your {name}'s bank.",
        )

    # --- The commands -------------------------------------------------------------------------

    def commands(self) -> list[Command]:
        name, what = self.kind.name, f"{{what:{self.kind.name}_kept}}"
        return [
            command(
                f"{name} bank",
                help=f"See what your {name} keeps together, and who has moved what.",
                verbs=[f"{name} vault", f"{name} chest"],
                group="People",
                details="Anyone in it can put things in. The leader and officers can take them "
                f"out, and with “{name} bank open” so can everyone else.",
            )(self.show),
            command(
                f"{name} deposit",
                "{sum:sum}",
                "all {all:held}",
                "{number:number} {item:held}",
                "{item:held}",
                help=f"Put money or things into your {name}'s bank.",
                verbs=[f"{name} bank add", f"{name} donate"],
                group="People",
            )(self.deposit),
            command(
                f"{name} withdraw",
                "{sum:sum}",
                f"all {what}",
                f"{{number:number}} {what}",
                what,
                help=f"Take money or things out of your {name}'s bank.",
                verbs=[f"{name} bank take", f"{name} take"],
                group="People",
            )(self.withdraw),
            command(
                f"{name} bank open",
                help=f"Let everyone in your {name} take things out of its bank.",
                group="People",
            )(self.open),
            command(
                f"{name} bank close",
                help="Let only the leader and officers take things out of the bank.",
                verbs=[f"{name} bank lock"],
                group="People",
            )(self.close),
        ]

    def show(self, turn: Turn) -> None:
        world, player, (id, group) = turn.world, turn.player, self.mine(turn)
        things, may = kept(world, id), self._may_take(group, player)
        who = "Everyone in it" if group.open else "Its leader and officers"
        space = f"{len(things)} of {self.kind.bank} things. {who} can take from it."
        lately = tuple(Row("", (text(entry),)) for entry in reversed(group.log[-LATELY:]))
        sections = [Section("", tuple(self._rows(world, id, group, may)), space)]
        if lately:
            sections.append(Section("Lately", lately))
        title = f"The bank of {group.title}"
        show_sheet(world, player, title, sections, f"{self.kind.name} bank")

    def _rows(self, world: World, id: str, group: Group, may: bool) -> Iterator[Row]:
        if world.game.money:
            yield Row("Money", (text(f"{world.game.money.say(group.money)}."),))
        for same in alike(kept(world, id)).values():
            take = link("Take one", f"{self.kind.name} withdraw #{same[0].id}")
            spans: tuple[Span, ...] = (text(f"{len(same)}. "), *((take,) if may else ()))
            yield Row(capital(world.name(same[0])), spans)

    def deposit(self, turn: Turn) -> None:
        world, player, (id, group) = turn.world, turn.player, self.mine(turn)
        self.check_here(turn)
        if turn.has("sum"):
            amount = turn.number("sum")
            said = check_can_pay(world, player, amount)
            self._pay(world, player, -amount)
            group.money += amount
        else:
            like = turn.entity("all" if turn.has("all") else "item")
            wanted = self.several(turn, like, self.loose(world, player))
            moved, reason = self._put_in(world, player, id, wanted)
            if not moved:
                raise Refused(reason)
            said = how_many(world, moved)
            turn.warn(reason)
        turn.tell(f"You put {said} into the bank of {group.title}.")
        note(world, group, player, f"put in {said}")

    def loose(self, world: World, who: Entity) -> list[Entity]:
        return [item for item in world.items(who.id) if not world.is_worn(item)]

    def several(self, turn: Turn, like: Entity, among: list[Entity]) -> list[Entity]:
        """The one they mean, or as many like it as they said."""
        same = [each for each in among if (each.proto, each.name) == (like.proto, like.name)]
        if turn.has("all"):
            return same or [like]
        if not turn.has("number"):
            return [like]
        number = turn.number("number")
        if not 1 <= number <= len(same):
            raise Refused(f"There are {len(same)} to choose from.")
        return same[:number]

    def _put_in(
        self, world: World, who: Entity, id: str, items: list[Entity]
    ) -> tuple[list[Entity], str]:
        """Put away as many as will go. Returns those, and why any others would not."""
        moved: list[Entity] = []
        for item in items:
            if world.is_worn(item):
                return moved, "Take it off first."
            if len(kept(world, id)) >= self.kind.bank:
                return moved, f"The bank is full. It holds {self.kind.bank} things."
            refused = world.game.refusal("drop", world, who, item, place_of(id))
            if reason := refused or leaning_on(world, who, item):
                return moved, reason
            world.move(item, place_of(id))
            moved.append(item)
        return moved, ""

    def withdraw(self, turn: Turn) -> None:
        world, player, (id, group) = turn.world, turn.player, self.mine(turn)
        self._check_may_take(group, player)
        self.check_here(turn)
        if turn.has("sum"):
            money, amount = world.game.money, turn.number("sum")
            if money is None or not 1 <= amount <= group.money:
                raise Refused(f"The bank has only {money.say(group.money) if money else 'things'}.")
            group.money -= amount
            self._pay(world, player, amount)
            said = money.say(amount)
        else:
            like = world.entities[turn.text("all" if turn.has("all") else "what")]
            taken: list[Entity] = []
            for item in self.several(turn, like, kept(world, id)):
                if not room_for(world, player, item):
                    turn.warn("You can't carry any more.")
                    break
                world.move(item, player.id)
                taken.append(item)
            if not taken:
                return
            said = how_many(world, taken)
        turn.tell(f"You take {said} from the bank of {group.title}.")
        note(world, group, player, f"took out {said}")

    @staticmethod
    def _pay(world: World, who: Entity, amount: int) -> None:
        if world.game.money:
            world.game.money.give(who, amount)

    def open(self, turn: Turn) -> None:
        self._set_open(turn, True)

    def close(self, turn: Turn) -> None:
        self._set_open(turn, False)

    def _set_open(self, turn: Turn, open: bool) -> None:
        world, player, (_, group) = turn.world, turn.player, self.mine(turn)
        if group.ranks[player.id] != LEADER:
            raise Refused("That is for its leader to do.")
        group.open = open
        who = "Everyone in it" if open else "Only its leader and officers"
        turn.tell(f"{who} can take things out of the bank now.")
        note(world, group, player, "opened it to everyone" if open else "closed it to members")


def how_many(world: World, items: list[Entity]) -> str:
    """Some things of one kind, in words."""
    if len(items) == 1:
        return world.label(items[0])
    kind = world.item(items[0])
    name = world.name(items[0])
    several = kind.plural_name if kind and not items[0].name else pluralise(name)
    return f"{len(items)} {several}"
