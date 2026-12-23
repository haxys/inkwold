"""Reading and running the examples in the documentation.

Fenced blocks are checked by the word after the fence:

* ``session <game> player|builder``: typed into a real server. Lines starting ``>`` are
  typed; the lines after one must appear in what comes back. Blocks in a document that name
  the same game and role carry on from each other.
* ``yaml <type>``: a definition of that type, which must load without problems.
* ``python file=<path>`` and ``yaml file=<path>``: files of an example game.
* ``sh``: must name real commands and options.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent.parent
FENCE = re.compile(r"^```(\w+)([^\n]*)\n(.*?)^```", re.M | re.S)


@dataclass(frozen=True)
class Block:
    document: str
    line: int
    language: str
    info: str
    body: str

    @property
    def where(self) -> str:
        return f"{self.document}:{self.line}"


@dataclass(frozen=True)
class Step:
    typed: str
    expected: tuple[str, ...]


def documents() -> list[Path]:
    return [ROOT / "README.md", ROOT / "CLAUDE.md", *sorted((ROOT / "docs").rglob("*.md"))]


def blocks(path: Path) -> list[Block]:
    text = path.read_text("utf-8")
    name = path.relative_to(ROOT).as_posix()
    return [
        Block(name, text[: m.start()].count("\n") + 1, m[1], m[2].strip(), m[3])
        for m in FENCE.finditer(text)
    ]


def steps(body: str) -> list[Step]:
    made: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        if line.startswith("> "):
            made.append((line[2:], []))
        elif line.strip():
            made[-1][1].append(line.strip())
    return [Step(typed, tuple(expected)) for typed, expected in made]


def sessions(path: Path) -> dict[tuple[str, str], list[tuple[Block, Step]]]:
    """Every session in a document, joined up by game and role."""
    joined: dict[tuple[str, str], list[tuple[Block, Step]]] = {}
    for block in blocks(path):
        if block.language == "session":
            game, role = block.info.split()
            joined.setdefault((game, role), []).extend((block, s) for s in steps(block.body))
    return joined
