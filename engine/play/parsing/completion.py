"""Finishing what a player has begun to type."""

from __future__ import annotations

from collections.abc import Iterator

from engine.play.parsing.commands import Pattern
from engine.play.parsing.reader import Reader
from engine.play.parsing.vocabulary import Vocabulary


def completions(vocabulary: Vocabulary, reader: Reader, line: str) -> list[str]:
    """Whole lines that could continue a line, the likeliest first."""
    return list(dict.fromkeys([*_actions(reader, line), *_commands(vocabulary, reader, line)]))


def _actions(reader: Reader, line: str) -> Iterator[str]:
    low = line.lower()
    for owner, verb, _ in reader.actions():
        full = verb if owner.kind == "room" else f"{verb} {reader.world.name(owner)}"
        if full.lower().startswith(low):
            yield full


def _commands(vocabulary: Vocabulary, reader: Reader, line: str) -> Iterator[str]:
    low = line.lower()
    verbs = sorted(
        vocabulary.open_to(reader.player), key=lambda p: (p[1].name != " ".join(p[0]), p[0])
    )
    for verb, command in verbs:
        head = " ".join(verb)
        if head.startswith(low) and low:
            yield head + (" " if any(command.patterns) else "")
        elif low.startswith(head + " "):
            typed, rest = line[: len(head) + 1], line[len(head) + 1 :]
            for pattern in command.patterns:
                yield from (typed + more for more in _along(vocabulary, reader, pattern, rest))


def _along(vocabulary: Vocabulary, reader: Reader, pattern: Pattern, typed: str) -> Iterator[str]:
    """Completions of what is typed along one form."""
    if not pattern:
        return
    token, rest = pattern[0], pattern[1:]
    low = typed.lower()

    def onward(said: str) -> Iterator[str]:
        """What may follow words that are complete."""
        size = len(said) + 1
        more = _along(vocabulary, reader, rest, typed[size:])
        yield from (f"{said} {next_}" for next_ in more)

    if isinstance(token, str):
        for literal in token.split("|"):
            if low.startswith(literal + " "):
                yield from onward(typed[: len(literal)])
            elif literal.startswith(low):
                yield literal + (" " if rest else "")
        return
    following = f" {rest[0].split('|')[0]}" if rest and isinstance(rest[0], str) else ""
    for option in list(vocabulary.slots[token[1]].complete(reader)):
        folded = option.lower()
        words = folded.split()
        if any(" ".join(words[i:]).startswith(low) for i in range(len(words))):
            yield option + following
        elif rest and low.startswith(folded + " "):
            yield from onward(option)
