"""What builders name in a command, and how they are answered."""

from __future__ import annotations

from functools import partial

from engine.content.problems import Problem
from engine.play.parsing.commands import command
from engine.server.turns import SessionTurn
from engine.studio.author import Rejected
from engine.text import Line, closest, link, text

building = partial(command, group="Building", needs="builder", layer="session")
"""Marks a command for those who may build."""


def named(turn: SessionTurn) -> tuple[str, str]:
    """The type and id of the definition that a command names."""
    type = type_of(turn)
    return type, id_of(turn, type)


def id_of(turn: SessionTurn, type: str, name: str = "id") -> str:
    """The id typed, where ``here`` stands for the current room or area."""
    typed = turn.text(name)
    if typed != "here":
        return typed
    if type not in ("room", "area") or not turn.room:
        raise Rejected("“here” can only stand for a room or an area.")
    return turn.room if type == "room" else turn.room.partition(".")[0]


def type_of(turn: SessionTurn) -> str:
    """The content type typed, in the singular or the plural."""
    typed, known = turn.text("type").lower(), turn.host.content.types.by_name
    for name in (typed, typed.removesuffix("s")):
        if name in known:
            return name
    near = closest(typed, known)
    hint = f"Did you mean {near!r}?" if near else f"There are: {', '.join(known)}."
    raise Rejected(f"There is no content type called {typed!r}. {hint}")


def show_code(turn: SessionTurn, source: str, limit: int = 120) -> None:
    """Show YAML as it is written, as far as it is worth reading in one go."""
    lines = source.rstrip().splitlines()
    for line in lines[:limit]:
        turn.show(Line("code", [text(line)]))
    if len(lines) > limit:
        turn.tell(f"… and {len(lines) - limit} more lines.", "quiet")


def show_problems(turn: SessionTurn, problems: list[Problem]) -> None:
    for problem in problems:
        turn.tell(f"{problem.where}: {problem.message}", "warning")


def drafted(turn: SessionTurn, type: str, id: str) -> None:
    """Say that something has been drafted, and what to do next or what is wrong with it."""
    _, problems = turn.studio.definition(turn.author, type, id)
    if problems:
        turn.tell(f"Drafted {type} {id}, but it needs attention:", "notice")
        show_problems(turn, problems)
    else:
        turn.spans(
            text(f"Drafted {type} {id}. "),
            link("preview", f"build preview {type} {id}"),
            text(", "),
            link("diff", "build diff"),
            text(" or "),
            link("publish", "build publish"),
            text("."),
        )
