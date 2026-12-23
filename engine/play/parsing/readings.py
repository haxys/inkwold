"""What reading a line can come to."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from engine.content.definitions import Action
from engine.play.parsing.commands import Command
from engine.text import Line, Span, link, text
from engine.world.components import Choice
from engine.world.entity import Entity


@dataclass(frozen=True, slots=True)
class Ready:
    """A command, with everything it needs."""

    command: Command
    args: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ReadyAction:
    """An authored verb on something in reach."""

    owner: Entity
    verb: str
    action: Action


@dataclass(frozen=True, slots=True)
class Ask:
    """More than one thing could be meant."""

    question: str
    choices: tuple[Choice, ...]


@dataclass(frozen=True, slots=True)
class Failed:
    """Nothing came of it, and why. The closest failure is the one worth telling."""

    message: str
    suggestions: tuple[str, ...] = ()
    closeness: int = 0

    def line(self) -> Line:
        spans: list[Span] = [text(self.message)]
        if self.suggestions:
            spans.append(text(" Did you mean "))
            for index, suggestion in enumerate(self.suggestions):
                if index:
                    spans.append(text(" or "))
                spans.append(link(suggestion))
            spans.append(text("?"))
        return Line("misread", spans, "quiet")


@dataclass(frozen=True, slots=True)
class Several:
    """Things to do one after another, each read when the one before it is done."""

    lines: tuple[str, ...]


Reading = Ready | ReadyAction | Ask | Failed | Several


def _rank(reading: Reading) -> tuple[int, int]:
    if isinstance(reading, Failed):
        return (1, reading.closeness)
    return (2, 0) if isinstance(reading, Ask) else (3, 0)


def better(old: Reading | None, new: Reading | None) -> Reading | None:
    """Whichever came nearer to making sense. The earlier one, if there is nothing in it."""
    if old is None or new is None:
        return old or new
    return new if _rank(new) > _rank(old) else old
