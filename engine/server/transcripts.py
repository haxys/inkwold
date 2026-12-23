"""What each player has read lately, so that they can pick up where they were."""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Container
from dataclasses import dataclass, field
from typing import Any

from engine.store import Store
from engine.text import Line

SCROLLBACK = 200

MAX_LOST = 100_000


@dataclass(slots=True)
class Transcript:
    """The recent lines one player has been sent, numbered so a client can catch up."""

    seq: int = 0
    lines: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=SCROLLBACK))
    written: deque[str] = field(default_factory=lambda: deque(maxlen=SCROLLBACK))
    """The same lines as JSON. Encoding each once keeps saving cheap."""
    saved: int = 0
    """The number of the last line in the database."""

    def add(self, line: Line) -> dict[str, Any]:
        self.seq += 1
        wire: dict[str, Any] = {"n": self.seq, "kind": line.kind, "spans": line.spans}
        if line.tone != "plain":
            wire["tone"] = line.tone
        if line.data:
            wire["data"] = line.data
        self.lines.append(wire)
        self.written.append(json.dumps(wire, ensure_ascii=False))
        return wire

    def dump(self) -> str:
        return f'{{"seq":{self.seq},"lines":[{",".join(self.written)}]}}'

    @classmethod
    def load(cls, body: str) -> Transcript:
        data = json.loads(body)
        found = cls(seq=data["seq"], saved=data["seq"])
        found.lines.extend(data["lines"])
        found.written.extend(json.dumps(line, ensure_ascii=False) for line in data["lines"])
        return found


class Scrollback:
    """Everyone's transcript, read from the database when it is wanted and written back later."""

    def __init__(self, store: Store) -> None:
        self._store = store
        self._transcripts: dict[str, Transcript] = {}

    def of(self, player: str) -> Transcript:
        found = self._transcripts.get(player)
        if found is None:
            saved = self._store.transcript(player)
            found = self._transcripts[player] = Transcript.load(saved) if saved else Transcript()
        return found

    def catch_up(self, player: str, seen: int) -> None:
        """After a crash the saved scrollback may end before what a client has already read.

        Numbering goes on from there, or the client would take new lines for old ones.
        """
        transcript = self.of(player)
        if transcript.seq < seen <= transcript.seq + MAX_LOST:
            transcript.seq = seen

    def forget(self, player: str) -> None:
        """Drop what someone has read, because they are gone."""
        self._transcripts.pop(player, None)

    def save(self, keep: Container[str], share: float = 1.0) -> None:
        """Write out what has changed, starting with whoever has waited longest.

        ``share`` is how much of it all to look after now. ``keep`` are those still reading;
        nobody else's is held once it is saved.
        """
        limit = len(self._transcripts) if share >= 1 else self._few(share)
        unsaved = [p for p, t in self._transcripts.items() if t.saved != t.seq][:limit]
        self._store.save_transcripts((p, self._transcripts[p].dump()) for p in unsaved)
        for player in unsaved:
            transcript = self._transcripts.pop(player)
            transcript.saved = transcript.seq
            self._transcripts[player] = transcript  # Now last in line.
        for player in [p for p, t in self._transcripts.items() if t.saved == t.seq]:
            if player not in keep:
                del self._transcripts[player]

    def _few(self, share: float) -> int:
        return max(4, int(len(self._transcripts) * share) + 1)
