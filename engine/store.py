"""Live state on disk: a SQLite database beside, and separate from, authored content.

The world is saved as a *checkpoint* plus a *journal* of every input since. After a crash,
restoring the checkpoint and replaying the journal gives back exactly what was lost.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engine.inputs import INPUTS, Input
from engine.world.changes import Changes

SCHEMA_VERSION = 2
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS entity (id TEXT PRIMARY KEY, body TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS journal (seq INTEGER PRIMARY KEY, body TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS account (
    name TEXT PRIMARY KEY, display TEXT NOT NULL, password TEXT,
    grants TEXT NOT NULL DEFAULT '[]', banned INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS character (
    name TEXT PRIMARY KEY, display TEXT NOT NULL, account TEXT NOT NULL REFERENCES account(name),
    played REAL NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS token (
    hash TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES account(name), created REAL NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS transcript (player TEXT PRIMARY KEY, body TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS draft (
    author TEXT NOT NULL, type TEXT NOT NULL, id TEXT NOT NULL, base TEXT, body TEXT NOT NULL,
    updated REAL NOT NULL, PRIMARY KEY (author, type, id)
) STRICT;
CREATE TABLE IF NOT EXISTS revision (
    id INTEGER PRIMARY KEY, author TEXT NOT NULL, at REAL NOT NULL, note TEXT NOT NULL,
    undoes INTEGER
) STRICT;
CREATE TABLE IF NOT EXISTS revision_change (
    revision INTEGER NOT NULL REFERENCES revision(id), type TEXT NOT NULL, id TEXT NOT NULL,
    before TEXT NOT NULL, after TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, at REAL NOT NULL, who TEXT NOT NULL, action TEXT NOT NULL,
    detail TEXT NOT NULL
) STRICT;
"""


UPGRADES = {
    # Until there could be several, an account was a character.
    1: "INSERT OR IGNORE INTO character SELECT name, display, name, created FROM account",
}
"""What brings a database of each older version up to the next."""


@dataclass(slots=True)
class Account:
    """One person: a password, what they may do, and the characters they play."""

    name: str
    display: str
    password: str | None = None
    grants: list[str] = field(default_factory=list)
    banned: bool = False


@dataclass(frozen=True, slots=True)
class Draft:
    """An unpublished change by one author. ``raw`` is None when it deletes something."""

    author: str
    type: str
    id: str
    base: str | None
    raw: Any
    updated: float = 0.0


@dataclass(frozen=True, slots=True)
class Revision:
    id: int
    author: str
    at: float
    note: str
    undoes: int | None
    changes: tuple[tuple[str, str, Any, Any], ...]
    """``(type, id, before, after)``."""


def _revision(row: tuple[Any, ...], changes: tuple[tuple[str, str, Any, Any], ...]) -> Revision:
    id, author, at, note, undoes = row
    return Revision(id, author, at, note, undoes, changes)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Store:
    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        self._upgrade(self.meta("schema") or SCHEMA_VERSION)

    def _upgrade(self, version: int) -> None:
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"this world was saved by a newer Inkwold (its database is version {version}, and "
                f"this one knows up to {SCHEMA_VERSION})"
            )
        with self.transaction():
            for old in range(version, SCHEMA_VERSION):
                self.db.execute(UPGRADES[old])
            self.set_meta("schema", SCHEMA_VERSION)

    def close(self) -> None:
        self.flush()
        self.db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self.flush()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def meta(self, key: str) -> Any:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_meta(self, key: str, value: Any) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, _json(value)))

    # --- World --------------------------------------------------------------------------------

    def log(self, item: Input) -> None:
        """Append an input to the journal. Writes are grouped until :meth:`flush`."""
        if not self.db.in_transaction:
            self.db.execute("BEGIN")
        self.db.execute("INSERT INTO journal (body) VALUES (?)", (item.model_dump_json(),))

    def flush(self) -> None:
        if self.db.in_transaction:
            self.db.execute("COMMIT")

    def checkpoint(
        self,
        header: dict[str, Any],
        changes: Changes,
        content: list[tuple[str, str, Any]] | None = None,
    ) -> None:
        """Save what has changed in the world, and clear the journal.

        ``content`` is what the world now runs on, given only when that has changed.
        """
        bodies = [(id, _json(body)) for id, body in changes.bodies.items()]
        with self.transaction():
            if changes.gone is None:
                self.db.execute("DELETE FROM entity")
            else:
                gone = [(id,) for id in changes.gone]
                self.db.executemany("DELETE FROM entity WHERE id = ?", gone)
            self.db.executemany("INSERT OR REPLACE INTO entity VALUES (?, ?)", bodies)
            self.set_meta("world", header)
            if content is not None:
                self.set_meta("content", content)
            self.db.execute("DELETE FROM journal")

    def load_world(self) -> tuple[dict[str, Any] | None, list[Input]]:
        """The last checkpoint, if any, and the inputs since."""
        header = self.meta("world")
        if header is None:
            return None, []
        rows = self.db.execute("SELECT id, body FROM entity")
        entities = {id: json.loads(body) for id, body in rows}
        rows = self.db.execute("SELECT body FROM journal ORDER BY seq")
        return {**header, "entities": entities}, [INPUTS.validate_json(b) for (b,) in rows]

    def load_content(self) -> list[tuple[str, str, Any]] | None:
        """The definitions the saved world was running on, which may not be those on disk."""
        saved = self.meta("content")
        return None if saved is None else [(type, id, raw) for type, id, raw in saved]

    # --- Accounts -----------------------------------------------------------------------------

    def account(self, name: str) -> Account | None:
        """The account of whoever plays the character with this name."""
        row = self.db.execute(
            "SELECT a.name, a.display, a.password, a.grants, a.banned FROM account a "
            "JOIN character c ON c.account = a.name WHERE c.name = ?",
            (name.casefold(),),
        ).fetchone()
        return Account(row[0], row[1], row[2], json.loads(row[3]), bool(row[4])) if row else None

    def characters(self, account: Account) -> list[str]:
        """The names of the characters on an account, the last one played first."""
        rows = self.db.execute(
            "SELECT display FROM character WHERE account = ? ORDER BY played DESC, name",
            (account.name.casefold(),),
        )
        return [display for (display,) in rows]

    def play(self, account: Account, character: str, now: float) -> None:
        """Note who an account is playing, adding the character to it if they are new."""
        self.db.execute(
            "INSERT INTO character VALUES (?, ?, ?, ?) "
            "ON CONFLICT (name) DO UPDATE SET played = excluded.played",
            (character.casefold(), character, account.name.casefold(), now),
        )

    def forget(self, character: str, player: str) -> None:
        """Take a character off their account, with everything they have read."""
        self.db.execute("DELETE FROM character WHERE name = ?", (character.casefold(),))
        self.db.execute("DELETE FROM transcript WHERE player = ?", (player,))

    def is_free(self, name: str, account: Account | None = None) -> bool:
        """Whether a name can be given to someone new.

        An account is known by its first character's name, which nobody else can have even once
        that character is gone.
        """
        name = name.casefold()
        held = self.db.execute("SELECT 1 FROM account WHERE name = ?", (name,)).fetchone()
        mine = account is not None and account.name == name
        return self.account(name) is None and (held is None or mine)

    def save_account(self, account: Account, now: float) -> None:
        self.db.execute(
            "INSERT INTO account VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (name) DO UPDATE SET "
            "password = excluded.password, grants = excluded.grants, banned = excluded.banned",
            (
                account.name.casefold(),
                account.display,
                account.password,
                _json(account.grants),
                int(account.banned),
                now,
            ),
        )

    def accounts(self) -> list[Account]:
        rows = self.db.execute("SELECT name FROM account ORDER BY name").fetchall()
        return [a for (name,) in rows if (a := self.account(name))]

    def add_token(self, hash: str, account: str, now: float) -> None:
        self.db.execute("INSERT INTO token VALUES (?, ?, ?)", (hash, account.casefold(), now))

    def token_account(self, hash: str, not_before: float) -> Account | None:
        row = self.db.execute(
            "SELECT account FROM token WHERE hash = ? AND created >= ?", (hash, not_before)
        ).fetchone()
        return self.account(row[0]) if row else None

    def drop_tokens(self, account: str) -> None:
        self.db.execute("DELETE FROM token WHERE account = ?", (account.casefold(),))

    # --- Transcripts --------------------------------------------------------------------------

    def save_transcripts(self, transcripts: Iterable[tuple[str, str]]) -> None:
        with self.transaction():
            self.db.executemany(
                "INSERT OR REPLACE INTO transcript VALUES (?, ?)",
                list(transcripts),
            )

    def transcript(self, player: str) -> str | None:
        row = self.db.execute("SELECT body FROM transcript WHERE player = ?", (player,)).fetchone()
        return str(row[0]) if row else None

    # --- Workshop -----------------------------------------------------------------------------

    def drafts(self, author: str) -> list[Draft]:
        rows = self.db.execute(
            "SELECT author, type, id, base, body, updated FROM draft WHERE author = ? "
            "ORDER BY type, id",
            (author,),
        )
        return [Draft(a, t, i, base, json.loads(body), at) for a, t, i, base, body, at in rows]

    def save_draft(self, draft: Draft) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO draft VALUES (?, ?, ?, ?, ?, ?)",
            (draft.author, draft.type, draft.id, draft.base, _json(draft.raw), draft.updated),
        )

    def drop_draft(self, author: str, type: str, id: str) -> bool:
        cursor = self.db.execute(
            "DELETE FROM draft WHERE author = ? AND type = ? AND id = ?", (author, type, id)
        )
        return cursor.rowcount > 0

    def add_revision(
        self,
        author: str,
        at: float,
        note: str,
        changes: Iterable[tuple[str, str, Any, Any]],
        undoes: int | None = None,
    ) -> int:
        """Record a publication and clear the author's drafts of what it covers."""
        with self.transaction():
            cursor = self.db.execute(
                "INSERT INTO revision (author, at, note, undoes) VALUES (?, ?, ?, ?)",
                (author, at, note, undoes),
            )
            revision = int(cursor.lastrowid or 0)
            for type, id, before, after in changes:
                self.db.execute(
                    "INSERT INTO revision_change VALUES (?, ?, ?, ?, ?)",
                    (revision, type, id, _json(before), _json(after)),
                )
                self.drop_draft(author, type, id)
        return revision

    def revisions(self, limit: int = 20, only: tuple[str, str] | None = None) -> list[Revision]:
        query = "SELECT id, author, at, note, undoes FROM revision"
        args: list[Any] = []
        if only:
            query += " WHERE id IN (SELECT revision FROM revision_change WHERE type = ? AND id = ?)"
            args += only
        rows = self.db.execute(query + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        return [_revision(row, self._changes(row[0])) for row in rows]

    def revision(self, id: int) -> Revision | None:
        row = self.db.execute(
            "SELECT id, author, at, note, undoes FROM revision WHERE id = ?", (id,)
        ).fetchone()
        return _revision(row, self._changes(id)) if row else None

    def undone(self) -> set[int]:
        rows = self.db.execute("SELECT undoes FROM revision WHERE undoes IS NOT NULL")
        return {id for (id,) in rows}

    def _changes(self, revision: int) -> tuple[tuple[str, str, Any, Any], ...]:
        rows = self.db.execute(
            "SELECT type, id, before, after FROM revision_change WHERE revision = ?", (revision,)
        )
        return tuple((t, i, json.loads(b), json.loads(a)) for t, i, b, a in rows)

    # --- Audit --------------------------------------------------------------------------------

    def audit(self, at: float, who: str, action: str, detail: str) -> None:
        self.db.execute(
            "INSERT INTO audit (at, who, action, detail) VALUES (?, ?, ?, ?)",
            (at, who, action, detail),
        )

    def audits(self, limit: int = 20) -> list[tuple[float, str, str, str]]:
        return self.db.execute(
            "SELECT at, who, action, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
