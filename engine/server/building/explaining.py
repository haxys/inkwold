"""Commands for finding out what can be built, and from what."""

from __future__ import annotations

from collections.abc import Iterable

from engine.content.rules import Rule, RuleBook
from engine.server.building.asking import building, type_of
from engine.server.turns import SessionTurn
from engine.studio.forms import Field, form_for
from engine.text import closest, join, link, strong, text
from engine.world.events import Event


@building(
    "build types",
    "",
    "{type:word}",
    help="List the kinds of content, or the fields of one.",
)
def types(turn: SessionTurn) -> None:
    known = turn.host.content.types.by_name
    if not turn.has("type"):
        for content_type in known.values():
            turn.spans(
                link(content_type.name, f"build types {content_type.name}"),
                text(f" — {content_type.help}"),
            )
        return
    for field in form_for(known[type_of(turn)].model):
        turn.spans(strong(field.name), text(_about(field)))


def _about(field: Field) -> str:
    return f"{' (required)' if field.required else ''} — {field.help or field.widget}"


@building(
    "build rules",
    "",
    "{word:word}",
    help="List the conditions, effects and events you can use, or explain one.",
    examples=["build rules give"],
)
def rules(turn: SessionTurn) -> None:
    book = turn.host.content.book
    if turn.has("word"):
        _explain(turn, book, turn.text("word"))
        return
    tables: dict[str, Iterable[str]] = {
        "Conditions": book.conditions,
        "Effects": book.effects,
        "Events for “on”": book.events,
    }
    for title, table in tables.items():
        names = join([link(name, f"build rules {name}")] for name in sorted(table))
        turn.spans(strong(f"{title}: "), *names, text("."))


def _explain(turn: SessionTurn, book: RuleBook, word: str) -> None:
    """Say what the condition, effect and event of this name do. There may be one of each."""
    kinds: dict[str, type[Rule] | type[Event] | None] = {
        "condition": book.conditions.get(word),
        "effect": book.effects.get(word),
        "event": book.events.get(word),
    }
    found = {noun: kind for noun, kind in kinds.items() if kind}
    for noun, kind in found.items():
        turn.spans(strong(f"{word} ({noun}): "), text(" ".join((kind.__doc__ or "").split())))
        if issubclass(kind, Rule):
            for field in form_for(kind):
                turn.spans(text(f"  {field.name}{_about(field)}"))
    if not found:
        near = closest(word, [*book.conditions, *book.effects, *book.events])
        turn.tell(f"There is no rule called {word!r}." + (f" Try {near!r}." if near else ""))
