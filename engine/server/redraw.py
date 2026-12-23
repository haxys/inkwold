"""Deciding whose screen to redraw, and when."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable

log = logging.getLogger("inkwold.server")

SOON = 0.03
LATER = 0.25
SLICE = 0.004
"""How long to go on drawing before letting other work in."""


class RedrawQueue:
    """Collects reasons to redraw into as few redraws as people won't notice.

    What a player does themselves shows almost at once. What others do near them can wait a
    moment, so a busy room is redrawn a few times a second and not for every footstep.
    """

    def __init__(self, draw: Callable[[str], None], observe: Callable[[float], None]) -> None:
        self._draw, self._observe = draw, observe
        self._due: dict[str, float] = {}
        self._timer: asyncio.Handle | None = None
        self._wakes = 0.0

    def add(self, player: str, soon: bool) -> None:
        due = asyncio.get_running_loop().time() + (SOON if soon else LATER)
        if due < self._due.get(player, float("inf")):
            self._due[player] = due
            self._wake_by(due)

    def close(self) -> None:
        self._due.clear()
        if self._timer:
            self._timer.cancel()

    def _wake_by(self, due: float) -> None:
        if self._timer and self._wakes <= due:
            return
        if self._timer:
            self._timer.cancel()
        self._wakes = due
        self._timer = asyncio.get_running_loop().call_at(due, self._work)

    def _work(self) -> None:
        self._timer = None
        loop = asyncio.get_running_loop()
        now, started = loop.time() + 0.001, time.perf_counter()
        ready = sorted((due, player) for player, due in self._due.items() if due <= now)
        for index, (_, player) in enumerate(ready):
            del self._due[player]
            try:
                self._draw(player)
            except Exception:  # One screen that can't be drawn must not cost anyone else theirs.
                log.exception("screen could not be drawn", extra={"player": player})
            if time.perf_counter() - started > SLICE and index < len(ready) - 1:
                # Not a timer: those are coarse on some systems, and the rest are already due.
                self._wakes = now
                self._timer = loop.call_soon(self._work)
                break
        self._observe(time.perf_counter() - started)
        if self._timer is None and self._due:
            self._wake_by(min(self._due.values()))
