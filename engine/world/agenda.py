"""Jobs that are to run later."""

from __future__ import annotations

import heapq
import json
from collections.abc import Iterator
from typing import Any


class Agenda:
    """Named jobs with the tick each is due and a serial number, so that none are ever equal."""

    def __init__(self, entries: list[list[Any]] | None = None) -> None:
        self._jobs: list[tuple[int, int, str, dict[str, Any]]] = [
            (due, serial, job, dict(data)) for due, serial, job, data in entries or ()
        ]

    def add(self, due: int, serial: int, job: str, data: dict[str, Any]) -> None:
        heapq.heappush(self._jobs, (due, serial, job, data))

    def due(self, tick: int) -> Iterator[tuple[str, dict[str, Any]]]:
        """Take the jobs whose time has come."""
        while self._jobs and self._jobs[0][0] <= tick:
            _, _, job, data = heapq.heappop(self._jobs)
            yield job, data

    def drop(self, id: str) -> None:
        """Call off every job about someone."""
        self._jobs = [entry for entry in self._jobs if id not in entry[3].values()]
        heapq.heapify(self._jobs)

    def dump(self) -> list[list[Any]]:
        """Everything still to come, soonest first."""
        return [list(entry) for entry in sorted(self._jobs, key=lambda e: e[:2])]


def plain(job: str, data: dict[str, Any]) -> dict[str, Any]:
    """A copy of a job's data as it will be saved. Refuses anything that could not be."""
    try:
        kept: dict[str, Any] = json.loads(json.dumps(data))
    except (TypeError, ValueError) as error:
        raise TypeError(f"the data for job {job!r} must be plain, to be saved: {error}") from None
    return kept
