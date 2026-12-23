"""What the tests of Cairnhold's stories share: a list of them, and ways past the fighting."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from engine.api import Entity
from games.cairnhold.skills.definitions import Learned
from games.cairnhold.vitals.falling import hurt
from tests.walker import Walker

Story = Callable[[Walker], None]
STORIES: dict[tuple[str, str], Story] = {}


def story(quest: str, ending: str) -> Callable[[Story], Story]:
    def keep(play: Story) -> Story:
        STORIES[(quest, ending)] = play
        return play

    return keep


def skilled(p: Walker, **skills: int) -> None:
    for name, value in skills.items():
        ref = f"{'craft' if name in ('smithing', 'trade') else 'ways'}.{name}"
        p.entity.need(Learned).skills[ref] = value


def creatures(p: Walker, kind: str) -> list[Entity]:
    return [e for e in p.simulation.world.of_kind("npc") if e.proto == kind]


def fell(p: Walker, kind: str) -> None:
    """See off one of a kind of creature here, without the fight. Fights have their own tests."""
    for _ in range(20):
        here = [e for e in creatures(p, kind) if e.place == p.entity.place]
        if here:
            hurt(p.simulation.world, here[0], 9999, p.entity)
            p.simulation.world.settle()
            p.wait(1)
            return
        p.wait(2)
    pytest.fail(f"no {kind} came to {p.place}")
