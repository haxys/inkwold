"""The content files a running world was made from, and what is wrong with them now."""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

from engine.content.contentset import ContentSet
from engine.content.files import content_files, load
from engine.content.problems import Problem, place
from engine.game import Game

log = logging.getLogger("inkwold.host")

type Stamps = dict[Path, tuple[int, int]]
"""When each file was last changed, and its size."""


class Library:
    """Reads a game's content files, and notices when they change."""

    def __init__(self, game: Game) -> None:
        self._game = game
        self._read: Stamps = {}
        self.problems: list[Problem] = []

    def read(self, previous: ContentSet | None) -> ContentSet:
        """What the files say. Where one is broken, what ``previous`` said of it still stands."""
        content = self._load(previous)
        self._report()
        return content

    def reread(self, current: ContentSet) -> ContentSet:
        """What the files say now, for a world that is running on ``current``.

        Everyone arrives in the first room, so the world keeps that until its file is put right.
        """
        content = self._load(current)
        if self._game.first_room_fault(content):
            content = self._keep_first_room(content, current)
        self._report()
        return content

    def _load(self, previous: ContentSet | None) -> ContentSet:
        game = self._game
        self._read = self._stamps()
        content, self.problems = load(game.roots, game.types, game.rules, previous)
        return content

    def _report(self) -> None:
        for problem in self.problems:
            log.warning("content problem", extra={"problem": str(problem)})

    def _keep_first_room(self, content: ContentSet, current: ContentSet) -> ContentSet:
        start = self._game.settings.start_room
        kept = current.entries["room", start]
        words = f"new players start here, so it is still in use; put {start} back in its file"
        where = place("room", start)
        self.problems.append(Problem(where, words, kept.path, kept.line, kept.key))
        return content.keeping(kept)

    def changed(self) -> bool:
        """Whether any file differs from when they were last read."""
        return self._stamps() != self._read

    def _stamps(self) -> Stamps:
        stamps = {}
        for path in content_files(self._game.roots, self._game.types):
            with contextlib.suppress(OSError):
                stat = path.stat()
                stamps[path] = (stat.st_mtime_ns, stat.st_size)
        return stamps
