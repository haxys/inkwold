"""What happens to groups, and how its members read it."""

from __future__ import annotations

from dataclasses import dataclass

from engine.play.groups.roll import Group
from engine.play.view import View
from engine.text import Line
from engine.world.entity import Entity
from engine.world.events import Event
from engine.world.world import World

WORDS = {
    "founded": "{actor found} {title}.",
    "asked": "{actor ask} {other} to join {title}.",
    "joined": "{actor join} {title}.",
    "left": "{actor leave} {title}.",
    "lapsed": "{actor} {have} been away a while, and {are} no longer in {title}.",
    "removed": "{actor put} {other} out of {title}.",
    "led": "{other} now {lead} {title}.",
    "officer": "{actor make} {other} an officer of {title}.",
    "member": "{actor make} {other} an ordinary member of {title}.",
    "ended": "That is the end of {title}.",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class GroupChanged(Event):
    """A group began, ended, or has different people in it. Its members read about it."""

    kind = "group_changed"
    group: str
    """Its id."""
    sort: str
    """What kind of group it is."""
    title: str
    how: str
    """One of founded, asked, joined, left, lapsed, removed, led, officer, member and ended."""
    other: str = ""
    """The id of whoever it was done to."""


def changed(
    world: World, id: str, group: Group, how: str, actor: Entity | None = None, other: str = ""
) -> None:
    """Let everyone in a group, and whoever it is about, know of a change to it."""
    readers = dict.fromkeys([*group.ranks, *([actor.id] if actor else []), *filter(None, [other])])
    world.emit(
        GroupChanged(
            actor=actor.id if actor else None,
            to=tuple(readers),
            group=id,
            sort=group.kind,
            title=group.title,
            how=how,
            other=other,
        )
    )


def narrate(event: GroupChanged, view: View) -> Line:
    mine, theirs = view.is_reader(event.actor), view.is_reader(event.other)
    words = WORDS[event.how].replace("{title}", event.title)
    words = words.replace("{have}", "have" if mine else "has").replace(
        "{are}", "are" if mine else "is"
    )
    words = words.replace("{lead}", "lead" if theirs else "leads")
    return view.line(event, words, "notice", other=event.other)
