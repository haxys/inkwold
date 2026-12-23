"""Questions whose answer is one of a few commands, picked by number or by name."""

from __future__ import annotations

from collections.abc import Sequence

from engine.text import Line, link, text
from engine.world.components import Attention, Choice
from engine.world.entity import Entity
from engine.world.world import World


def await_choice(player: Entity, question: str, choices: Sequence[Choice]) -> None:
    """Let the next line pick one of these, where a command has shown the list itself."""
    attention = player.need(Attention)
    attention.question, attention.choices = question, list(choices)


def offer_choices(world: World, player: Entity, question: str, choices: Sequence[Choice]) -> None:
    """Ask a question, list the answers, and let the next line pick one."""
    await_choice(player, question, choices)
    world.show(player, Line("question", [text(question)], "notice"))
    for index, choice in enumerate(choices, 1):
        span = link(f"{index}. {choice.label}", str(index))
        world.show(player, Line("option", [span], "plain", {"index": index}))
