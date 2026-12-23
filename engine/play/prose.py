"""Authored text, as one person reads it."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from engine.content.rules import RuleContext
from engine.content.types import Passage, read
from engine.world.entity import Entity
from engine.world.world import World


def fill(ctx: RuleContext, words: str) -> str:
    """Substitute ``{name}``, ``{here}`` and ``{this}`` in authored text."""
    if "{" not in words:
        return words
    names = {
        "name": ctx.world.name(ctx.actor) if ctx.actor else "someone",
        "here": ctx.world.name(ctx.here) if ctx.here else "here",
        "this": ctx.world.name(ctx.this) if ctx.this else "it",
    }
    for key, value in names.items():
        words = words.replace("{" + key + "}", value)
    return words


def read_out(ctx: RuleContext, prose: tuple[Passage, ...]) -> str:
    """The passages that fit, with their blanks filled in."""
    return fill(ctx, read(prose, ctx))


def tell_of(world: World, viewer: Entity, prose: tuple[Passage, ...]) -> str:
    """Authored text as one person reads it now."""
    return read_out(world.context(viewer), prose)


def remarks(world: World, sources: Iterable[Callable[..., str | None]], *args: Any) -> list[str]:
    """What a game's own rules have to add, leaving out any that fail."""
    said = [world.ask("remark", None, source, world, *args) for source in sources]
    return [words for words in said if words]
