"""A command about the connection, as it is carried out."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from engine.studio.author import Author
from engine.studio.studio import Studio
from engine.text import Line, Span, text
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.server.host import Host
    from engine.server.session import Session


@dataclass(slots=True)
class SessionTurn:
    """A session command being carried out."""

    session: Session
    args: dict[str, Any]
    raw: str

    @property
    def host(self) -> Host:
        return self.session.host

    @property
    def world(self) -> World:
        return self.session.world

    @property
    def player(self) -> Entity:
        return self.session.entity

    @property
    def author(self) -> Author:
        return self.session.author

    @property
    def studio(self) -> Studio:
        return self.host.studio

    @property
    def room(self) -> str:
        """The content id of the room they are in, or nothing."""
        here = self.world.where(self.player)
        return (here.proto or "") if here else ""

    def has(self, name: str) -> bool:
        return name in self.args

    def text(self, name: str, default: str = "") -> str:
        return str(self.args.get(name, default))

    def tell(self, words: str, tone: str = "plain") -> None:
        self.show(Line("told", [text(words)], tone))  # type: ignore[arg-type]

    def show(self, line: Line) -> None:
        self.session.show(line)

    def spans(self, *spans: Span, kind: str = "told") -> None:
        self.show(Line(kind, list(spans)))
