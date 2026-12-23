"""The work someone has been offered or has on, and how it is going."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from engine.content.definitions import Item, Npc, Room
from engine.content.rules import Goal, passes
from engine.play.carrying import carried
from engine.play.counting import place_name, several
from engine.play.errands.definition import BRING, DELIVER, Errand, ErrandTask
from engine.text import Line, capital, strong, text
from engine.world.entity import Component, Entity
from engine.world.names import npc_id
from engine.world.world import World


@dataclass(slots=True)
class Job:
    """What an errand turned out to be for someone."""

    task: int = 0
    """Which of the errand's tasks."""
    count: int = 1
    words: int = 0
    """Which way of asking."""
    done: int = 0
    parcel: str = ""
    """The thing to deliver, once they have been given it."""


@dataclass(slots=True)
class Errands(Component):
    """The work someone has been offered, and has on."""

    offers: dict[str, Job] = field(default_factory=dict)
    jobs: dict[str, Job] = field(default_factory=dict)
    last: dict[str, str] = field(default_factory=dict)
    """What each errand was the last time, so that the next is different."""
    rests: dict[str, int] = field(default_factory=dict)
    """The tick from which each giver has more."""
    done: dict[str, int] = field(default_factory=dict)
    """How often they have done each."""


# --- One piece of work ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Work:
    """An errand as it stands for one person, whether offered or taken on."""

    world: World
    who: Entity
    ref: str
    errand: Errand
    job: Job

    @property
    def task(self) -> ErrandTask:
        return self.errand.tasks[min(self.job.task, len(self.errand.tasks) - 1)]

    @property
    def goal(self) -> Goal | None:
        return self.world.game.rules.goals.get(self.errand.goal)

    @property
    def giver(self) -> Entity | None:
        return self.world.get(npc_id(self.errand.giver))

    def suitable(self) -> list[Entity]:
        """What they have on them that would do."""
        task = self.task
        if task.item is None:
            return []
        found = [i for i in carried(self.world, self.who, task.item) if not self.world.is_worn(i)]
        if self.errand.goal == DELIVER:
            return [i for i in found if i.id == self.job.parcel]
        return [i for i in found if passes(task.fit, self.world.context(self.who, i))]

    @property
    def progress(self) -> int:
        """How many of what was asked for they have seen to, or have on them."""
        done = len(self.suitable()) if self.errand.goal == BRING else self.job.done
        return min(self.job.count, done)

    @property
    def ready(self) -> bool:
        """Whether they need only tell someone. A delivery never is: it is made, and over."""
        return self.errand.goal != DELIVER and self.progress >= self.job.count

    # --- In words -----------------------------------------------------------------------------

    def fill(self, words: str) -> str:
        """Words with what is wanted, how many, for whom and where filled in."""
        task, content = self.task, self.world.content
        what = self._wanted()
        blanks = {
            "what": f"{what} {task.fitting}" if task.fitting else what,
            "count": str(self.job.count),
            "whom": several(content.find(Npc, task.npc), 1, "someone"),
            "where": place_name(content.find(Room, task.at or task.room)),
        }
        for name, value in blanks.items():
            words = words.replace("{" + name + "}", value)
        return capital(words)

    def _wanted(self) -> str:
        """What the goal is about, and how many of it."""
        task, content, count = self.task, self.world.content, self.job.count
        about = self.goal.needs[0] if self.goal else "item"
        if about == "room":
            return place_name(content.find(Room, task.room))
        if about == "npc":
            return several(content.find(Npc, task.npc), count, "someone")
        return several(content.find(Item, task.item), count, "something")

    @property
    def standing(self) -> str:
        """Where someone has got to with it, in a sentence or two."""
        errand, count = self.errand, self.job.count
        if self.ready:
            giver = several(self.world.content.find(Npc, errand.giver), 1, "someone")
            return f"Take them to {giver}." if errand.goal == BRING else f"Done. Tell {giver}."
        todo = self.fill(self.goal.says if self.goal else "")
        return f"{todo} So far, {self.progress} of {count}." if count > 1 else todo

    def show(self) -> None:
        """Tell them where they have got to with it."""
        line = Line("offers", [strong(self.errand.name), text(f": {self.standing}")])
        self.world.show(self.who, line)


def under_way(world: World, who: Entity) -> list[Work]:
    """What someone has on, without anything that has since been deleted."""
    state = who.get(Errands)
    return [
        Work(world, who, ref, errand, job)
        for ref, job in (state.jobs.items() if state else ())
        if (errand := world.content.find(Errand, ref)) and job.task < len(errand.tasks)
    ]


# --- In a journal -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Entry:
    """A job as a journal lists it."""

    name: str
    words: str
    at: str | None
    """The room to go to next, if it is one in particular."""


def entries(world: World, who: Entity) -> Sequence[Entry]:
    """The work someone has on."""
    return [Entry(w.errand.name, w.standing, _where_next(w)) for w in under_way(world, who)]


def _where_next(work: Work) -> str | None:
    if not work.ready:
        return work.task.at or work.task.room
    giver = work.giver
    return (giver.place or "").removeprefix("room/") if giver else None
