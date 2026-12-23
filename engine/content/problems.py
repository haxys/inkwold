"""What is wrong with content, said so that an author can fix it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

type Key = tuple[str, str]
"""The type and id of a definition."""
type Spot = tuple[str | int, ...]
"""Where in a definition something is: field names, and places in lists."""
type Fault = tuple[Spot, str]
"""A spot, and what is wrong there."""


def place(type: str, id: str, spot: Spot = ()) -> str:
    """How a definition, or somewhere in one, is named to its author."""
    return f"{type} {id} → {'.'.join(map(str, spot))}" if spot else f"{type} {id}"


@dataclass(frozen=True, slots=True)
class Problem:
    """Something wrong in a content file, said so an author can fix it."""

    where: str
    message: str
    path: Path | None = None
    line: int = 0
    key: Key | None = None
    fatal: bool = True
    """Whether the definition was left out. A dangling reference is reported but kept."""

    def __str__(self) -> str:
        spot = f"{self.path.as_posix()}:{self.line}: " if self.path else ""
        return f"{spot}{self.where}: {self.message}"
