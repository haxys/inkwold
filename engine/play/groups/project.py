"""What a project is, as builders write one."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.problems import Fault
from engine.content.types import ContentType, Definition, ItemRef, NpcRef, Part, Ref, RoomRef

ProjectRef = Annotated[str, Ref("project")]


class ProjectAsk(Part):
    """One thing a project needs: money, things handed in, or something done."""

    money: int = Field(default=0, ge=0, description="How much money.")
    item: ItemRef | None = None
    """What to hand in, or what the goal is about."""
    npc: NpcRef | None = None
    """Who the goal is about."""
    room: RoomRef | None = None
    """Where the goal is about."""
    goal: Annotated[str, Ref("goal")] | None = Field(
        default=None,
        description="Something that members do, counted for all of them together. Empty for money, "
        "or for things to hand in.",
    )
    count: int = Field(default=1, ge=1, le=10000)
    """How many, unless it is money."""

    @property
    def amount(self) -> int:
        return self.money or self.count


class Project(Definition):
    """Something that the members of a lasting group work towards together."""

    name: str
    """What it is called."""
    summary: str
    """What it is and why anyone would, in a sentence or two."""
    asks: tuple[ProjectAsk, ...] = Field(min_length=1)
    """Everything it needs. They can be seen to in any order, and by any member."""
    after: ProjectRef | None = None
    """The project to finish first, if any."""
    done: str = ""
    """What its members read when it is finished."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to every member's numbers, for as long as they belong."""
    brings: str = ""
    """What it brings, in a sentence."""
    fame: str = ""
    """What others read on looking at a member. Completes 'They belong to the Gulls, who ...'."""
    order: int = 50
    """Where it comes in lists."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        for index, ask in enumerate(self.asks):
            goal = content.book.goals.get(ask.goal or "")
            if goal is None:
                if bool(ask.money) == bool(ask.item):
                    yield ("asks", index), "ask for money, or for an item, or give it a goal"
            elif goal.counts is None:
                yield ("asks", index, "goal"), f"only one person at a time can {goal.name}"
            elif getattr(ask, goal.needs[0]) is None:
                yield ("asks", index), f"the goal {goal.name!r} needs: {goal.needs[0]}"
        if self.after == self.id:
            yield ("after",), "a project can't come after itself"


PROJECT = ContentType(
    "project",
    Project,
    "projects.yaml",
    "Something that the members of a lasting group work towards together.",
    "name: A New Roof\nsummary: It has rained in for years.\n"
    "asks: [{item: {item}, count: 20}]\nbrings: It is dry.\n",
)
