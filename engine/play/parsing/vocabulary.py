"""Every command a game has, and the words that lead to each."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace

from engine.play.parsing.commands import Command
from engine.play.parsing.slots import Slot
from engine.world.entity import Entity

type Verb = tuple[str, ...]


class Vocabulary:
    def __init__(self) -> None:
        self.commands: dict[str, Command] = {}
        self.slots: dict[str, Slot] = {}
        self._verbs: list[tuple[Verb, Command]] = []

    def add_slot(self, slot: Slot) -> None:
        if slot.name in self.slots:
            raise ValueError(f"slot {slot.name!r} is already registered")
        self.slots[slot.name] = slot

    def add(self, command: Command) -> None:
        if command.name in self.commands:
            raise ValueError(f"command {command.name!r} is already registered")
        for pattern in command.patterns:
            for token in pattern:
                if isinstance(token, tuple) and token[1] not in self.slots:
                    raise ValueError(f"command {command.name!r} uses unknown slot {token[1]!r}")
        self.commands[command.name] = command
        for verb in dict.fromkeys((command.name, *command.verbs)):
            self._verbs.append((tuple(verb.split()), command))
        # Longest first. A command's own name comes before another word for some other command,
        # so a game can have a "pick" of its own although the engine reads it as "take".
        self._verbs.sort(key=lambda pair: (-len(pair[0]), " ".join(pair[0]) != pair[1].name))

    def names(self) -> set[str]:
        """What each command that anyone may use is called."""
        return {name for name, command in self.commands.items() if not command.needs}

    def also(self, name: str, *verbs: str) -> None:
        """Let more words mean a command that is there."""
        known = self.commands.pop(name, None)
        if known is None:
            raise ValueError(f"there is no command {name!r} to add words to")
        self._verbs = [pair for pair in self._verbs if pair[1] is not known]
        self.add(replace(known, verbs=(*known.verbs, *verbs)))

    def open_to(self, player: Entity) -> Iterator[tuple[Verb, Command]]:
        """The verbs a player may use, longest first."""
        return ((verb, command) for verb, command in self._verbs if command.allowed(player))

    def begun(self, player: Entity, words: Sequence[str]) -> Iterator[tuple[Verb, Command]]:
        """The verbs that a line begins with."""
        for verb, command in self.open_to(player):
            if tuple(words[: len(verb)]) == verb:
                yield verb, command
