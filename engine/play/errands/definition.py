"""What an errand is, as builders write one."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Annotated

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.definitions import Npc
from engine.content.problems import Fault
from engine.content.rules import Conditions, Effects
from engine.content.types import ContentType, Definition, ItemRef, NpcRef, Part, Ref, RoomRef
from engine.text import article

BRING, DELIVER, VISIT = "bring", "deliver", "visit"
BLANKS = ("what", "count", "whom", "where")
"""What can be filled in when someone asks for something."""


class ErrandTask(Part):
    """One thing an errand might turn out to be."""

    item: ItemRef | None = None
    """What to bring or deliver, for a goal about items."""
    npc: NpcRef | None = None
    """Who it is for, or about."""
    room: RoomRef | None = None
    """Where to go, for a goal about places."""
    fewest: int = Field(default=1, ge=1, le=100)
    """The least that will be asked for."""
    most: int = Field(default=1, ge=1, le=100)
    """The most that will be asked for."""
    at: RoomRef | None = Field(
        default=None, description="Where to go about it. The hint then says which way that is."
    )
    when: Conditions = Field(default=(), description="Only ask people for whom these hold.")
    fit: Conditions = Field(
        default=(), description="What each item brought must be, besides the right kind."
    )
    fitting: str = Field(
        default="", description="Says what 'fit' asks for, after the item: 'of your own making'."
    )
    each: Effects = Field(
        default=(),
        description="Runs once for every one that was asked for. 'this' is what was brought.",
    )


class Errand(Definition):
    """A small job that someone always has more of."""

    name: str
    """What the journal calls it."""
    giver: NpcRef
    """Who asks for it, and who to tell when it is done."""
    goal: Annotated[str, Ref("goal")]
    """What sort of job it is: bring, deliver, visit, or something this game counts."""
    tasks: tuple[ErrandTask, ...] = Field(min_length=1)
    """What it can turn out to be. One is picked each time."""
    asks: tuple[str, ...] = Field(min_length=1)
    """Ways of asking. {what}, {count}, {whom} and {where} are filled in."""
    thanks: tuple[str, ...] = Field(min_length=1)
    """Ways of saying thank you."""
    lead: str = Field(
        default="", description="Where to find it, for someone who asks about work elsewhere."
    )
    when: Conditions = Field(default=(), description="Only offered while these hold.")
    do: Effects = Field(default=(), description="Runs when it is done, however many it was.")
    rest: int = Field(default=0, ge=0, description="Minutes before they have more for this player.")

    def faults(self) -> Iterator[Fault]:
        for index, task in enumerate(self.tasks):
            if task.fewest > task.most:
                yield ("tasks", index, "fewest"), "fewest is more than 'most'"
        for name in ("asks", "thanks"):
            for index, words in enumerate(getattr(self, name)):
                for blank in re.findall(r"\{(\w*)\}", words):
                    if blank not in BLANKS:
                        known = ", ".join("{" + b + "}" for b in BLANKS)
                        yield (name, index), f"nothing fills in {{{blank}}} here; there is {known}"

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        goal = content.book.goals.get(self.goal)
        for index, task in enumerate(self.tasks):
            for need in goal.needs if goal else ():
                if getattr(task, need) is None:
                    yield ("tasks", index), f"the goal {self.goal!r} needs {article(need)}"
            person = content.find(Npc, task.npc)
            if person and person.many and self.goal == DELIVER:
                yield ("tasks", index, "npc"), "there are many of these; name one person"


ERRAND = ContentType(
    "errand",
    Errand,
    "errands.yaml",
    "A small job that someone always has more of, never the same twice running.",
    "name: The usual\ngiver: {npc}\ngoal: bring\nasks: ['I could do with {{what}}.']\n"
    "thanks: ['Just the thing.']\ntasks: [{item: {item}, most: 3}]\n",
)
