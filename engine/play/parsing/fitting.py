"""Fitting words to one command's forms, such as ``{item:held} to {who:character}``."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from engine.play.parsing.commands import Command, Pattern
from engine.play.parsing.nouns import Found, Match, Unsure
from engine.play.parsing.reader import Reader
from engine.play.parsing.readings import Ask, Failed, Reading, Ready, better
from engine.play.parsing.slots import Slot
from engine.play.parsing.words import Word, unsplit
from engine.text import listing
from engine.world.components import Choice


@dataclass(frozen=True, slots=True)
class Fitting:
    """One attempt to read a line as one command."""

    reader: Reader
    command: Command
    slots: Mapping[str, Slot]

    def fit(self, verb: Sequence[Word], rest: Sequence[Word]) -> Reading:
        """Try every form against the words after the verb. The first that fits is it."""
        best: Reading | None = None
        for pattern in self.command.patterns:
            best = better(best, self._fit(pattern, rest, {}, verb))
            if isinstance(best, Ready):
                return best
        if best is None:
            wanted = f"Try: {listing((f'“{u}”' for u in self.command.usage), 'or')}."
            return Failed(f"{self.command.help} {wanted}", closeness=1)
        return best

    def _fit(
        self, pattern: Pattern, words: Sequence[Word], args: dict[str, Any], before: Sequence[Word]
    ) -> Reading | None:
        """Fit what is left of a form to what is left of the line. ``before`` is what is done."""
        if not pattern:
            return None if words else Ready(self.command, args)
        token, rest = pattern[0], pattern[1:]
        if isinstance(token, str):
            if words and words[0].low in token.split("|"):
                return self._fit(rest, words[1:], args, [*before, words[0]])
            return None
        name, kind = token
        slot, best = self.slots[kind], None
        for size in _lengths(rest, words):
            taken, tail = words[:size], words[size:]
            result = slot.resolve(self.reader, taken)
            if isinstance(result, Found):
                filled = {**args, name: result.value}
                best = better(best, self._fit(rest, tail, filled, [*before, *taken]))
            else:
                best = better(best, _short_of(result, before, tail))
            if isinstance(best, Ready):
                return best
        return best


def _lengths(rest: Pattern, words: Sequence[Word]) -> Iterator[int]:
    """How many words a slot might take, most first, leaving enough for the rest of the form."""
    longest = len(words) - len(rest)
    if longest < 1:
        return
    if not rest:
        yield longest
        return
    for size in range(longest, 0, -1):
        following = rest[0]
        if not isinstance(following, str) or words[size].low in following.split("|"):
            yield size


def _short_of(result: Match, before: Sequence[Word], tail: Sequence[Word]) -> Reading | None:
    """What to say when a slot's words don't settle on one thing."""
    if isinstance(result, Unsure):
        head, end = unsplit(before), unsplit(tail)
        choices = tuple(
            Choice(label, f"{head} {pick} {end}".strip()) for label, pick in result.options
        )
        labels = listing((label for label, _ in result.options), "or")
        return Ask(f"Which do you mean: {labels}?", choices)
    if isinstance(result, Found) or not result.message:
        return None
    # Not being a number says little, so any other reason is told instead.
    closeness = result.closeness if result.closeness < 0 else max(2, result.closeness)
    return Failed(result.message, closeness=closeness)
