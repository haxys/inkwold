"""Screens are redrawn promptly for the person acting, and sparingly for everyone else."""

from __future__ import annotations

import asyncio
import time
from itertools import pairwise
from pathlib import Path

from engine.server.redraw import LATER, SLICE, RedrawQueue
from tests.servers import service


async def test_many_changes_make_one_redraw() -> None:
    drawn: list[str] = []
    queue = RedrawQueue(drawn.append, lambda _: None)
    for _ in range(50):
        queue.add("bo", soon=False)
    queue.add("ada", soon=True)
    await asyncio.sleep(LATER / 2)
    assert drawn == ["ada"]
    await asyncio.sleep(LATER)
    assert drawn == ["ada", "bo"]


async def test_a_screen_that_cannot_be_drawn_costs_nobody_else_theirs() -> None:
    drawn: list[str] = []

    def draw(player: str) -> None:
        if player == "ada":
            raise ValueError("a bug")
        drawn.append(player)

    queue = RedrawQueue(draw, lambda _: None)
    for _ in range(2):
        queue.add("ada", soon=True)
        queue.add("bo", soon=True)
        await asyncio.sleep(LATER / 2)
    assert drawn == ["bo", "bo"]


async def test_acting_brings_a_waiting_redraw_forward() -> None:
    drawn: list[str] = []
    queue = RedrawQueue(drawn.append, lambda _: None)
    queue.add("bo", soon=False)
    queue.add("bo", soon=True)
    queue.add("bo", soon=False)
    await asyncio.sleep(LATER / 2)
    assert drawn == ["bo"]
    await asyncio.sleep(LATER)
    assert drawn == ["bo"]


async def test_a_crowd_is_drawn_in_slices_that_let_others_in() -> None:
    drawn: list[str] = []
    turns = 0

    def draw(player: str) -> None:
        time.sleep(SLICE / 3)
        drawn.append(player)

    queue = RedrawQueue(draw, lambda _: None)
    for number in range(30):
        queue.add(str(number), soon=True)
    while len(drawn) < 30:
        await asyncio.sleep(0)
        turns += bool(drawn)
    assert turns >= 5
    assert len(set(drawn)) == 30


async def test_the_clock_moves_evenly_when_nothing_else_does(tmp_path: Path) -> None:
    async with service(tmp_path, speed=10) as world:
        ada = await world.join("Ada")
        await asyncio.sleep(0.3)
        before = len(ada.messages)
        await asyncio.sleep(2)
        views = [m["parts"] for m in ada.messages[before:] if m["t"] == "view"]
        times = [parts["clock"]["time"] for parts in views if "clock" in parts]
        minutes = [int(t[:2]) * 60 + int(t[3:]) for t in times]
        assert len(minutes) >= 15
        assert {b - a for a, b in pairwise(minutes)} == {1}
