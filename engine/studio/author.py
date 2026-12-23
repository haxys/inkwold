"""Who is building, and how they are told no."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from engine.content.problems import Problem


class Rejected(Exception):
    """A workshop request that cannot be carried out, worded for the builder."""

    def __init__(self, message: str, problems: Iterable[Problem] = ()) -> None:
        super().__init__(message)
        self.problems = list(problems)


@dataclass(frozen=True, slots=True)
class Author:
    """Who is editing, and the areas they may touch."""

    name: str
    grants: tuple[str, ...]

    def may_edit(self, area: str) -> bool:
        wanted = {"admin", "builder:*", f"builder:{area}"}
        return bool(wanted & set(self.grants))
