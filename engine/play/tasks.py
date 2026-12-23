"""Work that takes time: begun now, done later, and broken off by walking away."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from engine.text import near_miss
from engine.world.components import Task
from engine.world.entity import Entity, Scalar
from engine.world.events import Departed, Left
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

type TaskStep = Callable[[World, Entity, dict[str, Any]], None]
"""``(world, who, data)``: what happens when a task is done, or broken off."""


def begin_task(
    world: World,
    who: Entity,
    name: str,
    ticks: int,
    data: Mapping[str, Scalar] | None = None,
    doing: str = "",
) -> None:
    """Start someone on a task that ``Game.add_task`` named. It takes the place of any other.

    ``data`` is handed back when the time is up. ``doing`` completes *Ada is …*.
    """
    if name not in world.game.tasks:
        raise ValueError(f"there is no task called {name!r}{near_miss(name, world.game.tasks)}")
    who.put(Task(name, world.tick, world.tick + max(1, ticks), dict(data or {}), doing))


def task_of(world: World, who: Entity) -> Task | None:
    """What someone is in the middle of, if anything."""
    return who.get(Task)


def interrupt(world: World, who: Entity) -> bool:
    """Break off what someone is doing. Returns whether there was anything to break off."""
    task = who.get(Task)
    if task is None:
        return False
    del who.parts[Task]
    broken = world.game.tasks.get(task.name, (None, None))[1]
    if broken:
        world.attempt("task", broken, world, who, dict(task.data))
    return True


def work(world: World) -> None:
    """Finish everything whose time has come."""
    for who in [*world.players(), *world.of_kind("npc")]:
        task = who.get(Task)
        if task is None or task.ends > world.tick or world.get(who.id) is not who:
            continue
        del who.parts[Task]
        if task.name in world.game.tasks:
            world.attempt("task", world.game.tasks[task.name][0], world, who, dict(task.data))


def _walk_off(world: World, event: Departed | Left) -> None:
    who = world.get(event.actor)
    if who:
        interrupt(world, who)


def install(game: Game) -> None:
    game.add_system("tasks", work)
    game.on(Departed, _walk_off)
    game.on(Left, _walk_off)
