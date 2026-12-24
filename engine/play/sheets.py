"""Sheets: a page about one thing, such as a character, shown apart from the story.

A browser opens it over the story, and a terminal prints it. It is made of ordinary lines, so what
can be clicked in one can be typed in the other.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from engine.play.panels import Row
from engine.text import Line, strong, text
from engine.world.entity import Entity
from engine.world.world import World


@dataclass(frozen=True, slots=True)
class Section:
    """One part of a sheet: a heading, a sentence, and rows. Without a title it has no heading."""

    title: str
    rows: tuple[Row, ...] = ()
    note: str = ""
    """A sentence under the heading."""


def show_sheet(
    world: World, player: Entity, title: str, sections: Iterable[Section], again: str = ""
) -> None:
    """Show someone a sheet. Showing another, or the same again, takes its place.

    ``again`` is the command that shows it. While the sheet is open, a browser uses it to keep the
    sheet up to date as things happen, and shows the latest of them at the top. Once the command
    answers with anything but a sheet, the browser closes it.
    """
    opened = {"sheet": "open", "again": again}
    world.show(player, Line("sheet", [strong(title)], "place", opened))
    for section in sections:
        if section.title:
            heading = Line("sheet", [strong(section.title)], "plain", {"sheet": "section"})
            world.show(player, heading)
        if section.note:
            world.show(player, Line("sheet", [text(section.note)], "quiet", {"sheet": "note"}))
        for row in section.rows:
            label = [text(f"{row.label}: ")] if row.label else []
            data = {"sheet": "row", "label": row.label, "gauge": row.gauge}
            world.show(player, Line("sheet", [*label, *row.spans], "plain", data))
