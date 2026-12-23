"""What players can type, and one turn of doing it."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

from engine.play.parsing.reader import Detail, Reader
from engine.text import Line
from engine.world.components import Authority
from engine.world.entity import Entity
from engine.world.world import World

type Layer = Literal["world", "session"]
type Needs = Literal["", "builder", "admin"]
type Pattern = tuple[tuple[str, str] | str, ...]
"""One form: words, and slots as ``(name, kind)``."""


class Refused(Exception):
    """A command that cannot go on. The player is told why, and nothing else happens."""


@dataclass(slots=True)
class Turn:
    """One command being carried out: who, what they said, and what it resolved to."""

    world: World
    player: Entity
    args: dict[str, Any] = field(default_factory=dict)
    """What each slot matched, by its name in the form."""
    raw: str = ""
    """The line as typed."""

    @property
    def here(self) -> Entity:
        """The room the player is in."""
        return self.world.here(self.player)

    @property
    def reader(self) -> Reader:
        """What the player can see and reach."""
        return Reader(self.world, self.player)

    def entity(self, name: str) -> Entity:
        """The entity a slot matched. If it matched scenery, the player is told no and the
        command stops here."""
        value = self.args[name]
        if isinstance(value, Detail):
            raise Refused(f"You can only look at the {value.names[0]}.")
        if not isinstance(value, Entity):
            raise TypeError(f"{name} is not an entity")
        return value

    def text(self, name: str) -> str:
        """What a slot matched, as text."""
        return str(self.args[name])

    def number(self, name: str) -> int:
        """What a ``number`` slot matched."""
        return int(self.args[name])

    def has(self, name: str) -> bool:
        """Whether the form that matched had this slot."""
        return name in self.args

    def tell(self, words: str, tone: str = "plain") -> None:
        """Answer the player privately."""
        self.world.tell(self.player, words, tone)

    def show(self, line: Line) -> None:
        """Show the player a line of its own kind, such as one row of a list."""
        self.world.show(self.player, line)

    def warn(self, reason: str | None) -> None:
        """Say why something can't be done, if there is a reason."""
        if reason:
            self.tell(reason, "warning")


@dataclass(frozen=True)
class Command:
    """Something a player can type.

    ``layer`` is ``world`` for commands that act inside the simulation (and are therefore
    recorded for replay) and ``session`` for those about the connection or the workshop.
    """

    name: str
    verbs: tuple[str, ...]
    forms: tuple[str, ...]
    help: str
    run: Callable[[Any], None]
    """Takes a :class:`Turn`, or the session layer's equivalent."""
    group: str = "Doing"
    details: str = ""
    examples: tuple[str, ...] = ()
    needs: Needs = ""
    layer: Layer = "world"

    @cached_property
    def patterns(self) -> tuple[Pattern, ...]:
        """The forms, split into words and slots."""
        return tuple(tuple(_token(t) for t in form.split()) for form in self.forms)

    @property
    def usage(self) -> list[str]:
        """How to type it, for help."""
        plain = (re.sub(r"\{(\w+)(?::\w+)?\}", r"<\1>", form) for form in self.forms)
        return [f"{self.name} {form}".strip() for form in plain]

    def allowed(self, player: Entity) -> bool:
        """Whether this player may use it."""
        if not self.needs:
            return True
        authority = player.get(Authority)
        if authority is None:
            return False
        return authority.admin if self.needs == "admin" else authority.builds()


def _token(source: str) -> tuple[str, str] | str:
    match = re.fullmatch(r"\{(\w+)(?::(\w+))?\}", source)
    return (match[1], match[2] or match[1]) if match else source


def command(
    name: str,
    *forms: str,
    help: str,
    verbs: Iterable[str] = (),
    group: str = "Doing",
    details: str = "",
    examples: Iterable[str] = (),
    needs: Literal["", "builder", "admin"] = "",
    layer: Literal["world", "session"] = "world",
) -> Callable[[Callable[..., None]], Command]:
    """Turn a function taking a :class:`Turn` into a :class:`Command`."""

    def build(run: Callable[..., None]) -> Command:
        return Command(
            name,
            tuple(verbs),
            forms or ("",),
            help,
            run,
            group,
            details,
            tuple(examples),
            needs,
            layer,
        )

    return build
