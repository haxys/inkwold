"""The workshop: drafts, validation, diffs, publishing and undo.

Every edit begins as a draft private to its author. Publishing checks the whole set
together, writes it to the content files, and records a revision that can be undone. Each
draft remembers a digest of what it was based on, so a change made elsewhere in the
meantime is reported as a conflict and never overwritten.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from engine.content.contentset import Change, ContentSet, Entry, digest
from engine.content.files import locate
from engine.content.problems import Problem, place
from engine.content.types import Definition
from engine.content.writing import Conflict, disk_value, rehearse, write
from engine.content.yaml import parse_yaml
from engine.store import Draft, Revision, Store
from engine.studio.author import Author, Rejected
from engine.studio.forms import field_at, form_for
from engine.studio.paths import APPEND, change, steps_of
from engine.studio.review import Difference, advice, difference, overreach
from engine.studio.style import kept
from engine.text import closest

NEW = "new"
"""Stands for the version of something that does not exist yet."""


@dataclass(frozen=True, slots=True)
class Published:
    revision: int
    changes: tuple[Change, ...]
    warnings: tuple[Problem, ...] = ()


class Studio:
    def __init__(
        self,
        store: Store,
        root: Path,
        live: Callable[[], ContentSet],
        keep: Mapping[tuple[str, str], str] | None = None,
        locked: str = "",
    ) -> None:
        """``keep`` names definitions the game can't do without, and says why.

        ``locked`` says why nobody may change anything here, if nobody may.
        """
        self.locked = locked
        self.keep = keep or {}
        self.store = store
        self.root = root
        self.live = live

    # --- Reading ------------------------------------------------------------------------------

    def drafts(self, author: Author) -> list[Draft]:
        return self.store.drafts(author.name)

    def draft(self, author: Author, type: str, id: str) -> Draft | None:
        return next((d for d in self.drafts(author) if (d.type, d.id) == (type, id)), None)

    def raw(self, author: Author, type: str, id: str) -> Any:
        """What the author would see: their draft if there is one, else what is live."""
        draft = self.draft(author, type, id)
        if draft:
            return copy.deepcopy(draft.raw)
        entry = self.live().entries.get((type, id))
        return copy.deepcopy(entry.raw) if entry else None

    def base(self, author: Author, type: str, id: str) -> str:
        """A mark of the version an author is looking at, to hand back when they save it."""
        draft = self.draft(author, type, id)
        entry = self.live().entries.get((type, id))
        return (draft.base if draft else entry.digest if entry else None) or NEW

    def search(self, author: Author, query: str, type: str = "", limit: int = 30) -> list[Entry]:
        """Definitions whose id, name or text contain every word, the author's drafts included."""
        words = query.lower().split()
        found = []
        content = self.candidate(author)[0] if self.drafts(author) else self.live()
        for entry in content.entries.values():
            if type and entry.type != type:
                continue
            title = f"{entry.id} {getattr(entry.definition, 'name', '')}".lower()
            body = f"{title} {entry.raw}".lower()
            if all(w in body for w in words):
                found.append((not all(w in title for w in words), entry.key, entry))
        found.sort(key=lambda f: f[:2])
        return [entry for _, _, entry in found[:limit]]

    # --- Drafting -----------------------------------------------------------------------------

    def put(self, author: Author, type: str, id: str, raw: Any, seen: str = "") -> Draft:
        """Draft a definition's full contents, or its deletion when ``raw`` is None.

        ``seen`` is the :meth:`base` an editor was opened with. Something published since
        then is a conflict, even though this is the author's first save.
        """
        self.allow(author, type, id)
        if raw is None and (type, id) in self.keep:
            raise Rejected(f"{type} {id} can't be deleted. {self.keep[type, id]}")
        live = self.live().entries.get((type, id))
        existing = self.draft(author, type, id)
        base = existing.base if existing else (live.digest if live else None)
        if seen and not existing:
            base = None if seen == NEW else seen
        draft = Draft(author.name, type, id, base, raw, time.time())
        self.store.save_draft(draft)
        return draft

    def submit(self, author: Author, type: str, id: str, raw: Any, seen: str = "") -> Draft | None:
        """Draft what an editor sent back, keeping the way unchanged parts were written.

        Returns None, and leaves no draft, if it says just what is live already.
        """
        self.allow(author, type, id)
        raw = kept(self.raw(author, type, id), raw, self.live().book)
        live = self.live().entries.get((type, id))
        if live and digest(raw) == live.digest and seen in ("", live.digest):
            self.store.drop_draft(author.name, type, id)
            return None
        return self.put(author, type, id, raw, seen)

    def create(self, author: Author, type: str, id: str, fields: dict[str, Any]) -> Draft:
        if self.raw(author, type, id) is not None:
            raise Rejected(f"There is already a {type} called {id}.")
        return self.put(author, type, id, fields)

    def clone(self, author: Author, type: str, source: str, target: str) -> Draft:
        raw = self.raw(author, type, source)
        if raw is None:
            raise Rejected(self._unknown(author, type, source))
        return self.create(author, type, target, raw)

    def delete(self, author: Author, type: str, id: str) -> list[str]:
        """Draft a deletion. Returns what still refers to it."""
        draft = self.draft(author, type, id)
        if draft and draft.base is None:
            self.store.drop_draft(author.name, type, id)
            return []
        if (type, id) not in self.live().entries:
            raise Rejected(self._unknown(author, type, id))
        self.put(author, type, id, None)
        return [f"{t} {i}" for t, i in self.live().users_of(type, id)]

    def set(self, author: Author, type: str, id: str, path: str, value: Any) -> Draft:
        """Change one field. ``path`` is dotted; a trailing ``+`` appends; None removes."""
        raw = self.raw(author, type, id)
        if raw is None:
            raise Rejected(self._unknown(author, type, id))
        change(raw, path, value)
        return self.put(author, type, id, raw)

    def parse_value(self, type: str, path: str, typed: str) -> Any:
        """Read a typed value the way its field expects: plain text stays text."""
        content_type = self.live().types.by_name[type]
        field = field_at(form_for(content_type.model), steps_of(path))
        if field and path.endswith(APPEND):
            field = field.item
        structured = typed.lstrip().startswith(("[", "{", "- "))
        if field and field.widget in ("text", "long", "ref", "choice", "prose") and not structured:
            return typed.replace("\\n", "\n")
        try:
            return parse_yaml(typed)
        except ValueError as error:
            raise Rejected(f"That value can't be read: {error}") from None

    def link(self, author: Author, origin: str, way: str, target: str, back: str = "") -> list[str]:
        """Connect two rooms, both ways when ``back`` names the return exit.

        Returns the rooms it changed. An exit that already leads there is left alone, with
        whatever locks it.
        """
        changed = []
        rooms = {id: self.raw(author, "room", id) for id in (origin, target)}
        for id, raw in rooms.items():
            if raw is None:
                raise Rejected(self._unknown(author, "room", id))
        for id, exit, to in ((origin, way, target), (target, back, origin)):
            old = (rooms[id].get("exits") or {}).get(exit)
            old = old.get("to") if isinstance(old, dict) else old
            if old and old != to:
                raise Rejected(
                    f"{exit} from {id} already leads to {old}, so nothing was changed. To move it, "
                    f"first type “build unset room {id} exits.{exit}”."
                )
            if exit and not old:
                changed.append((id, exit, to))
        for id, exit, to in changed:
            self.set(author, "room", id, f"exits.{exit}", to)
        return [id for id, _, _ in changed]

    def discard(self, author: Author, type: str = "", id: str = "") -> int:
        wanted = [d for d in self.drafts(author) if not type or (d.type, d.id) == (type, id)]
        return sum(self.store.drop_draft(author.name, d.type, d.id) for d in wanted)

    def rebase(self, author: Author, type: str, id: str) -> None:
        """Keep the author's version of something, accepting that it replaces a newer one."""
        draft = self.draft(author, type, id)
        if draft is None:
            raise Rejected(f"You have no draft of {type} {id}.")
        path, key = locate(self.root, self.live().types, type, id)
        current = disk_value(path, key)
        base = _mark(current)
        self.store.save_draft(Draft(author.name, type, id, base, draft.raw, time.time()))

    # --- Reviewing ----------------------------------------------------------------------------

    def changes(self, author: Author) -> list[Change]:
        return [Change(d.type, d.id, d.raw) for d in self.drafts(author)]

    def candidate(self, author: Author) -> tuple[ContentSet, list[Problem]]:
        """The world as it would be with the author's drafts, and what is wrong with them."""
        changes = self.changes(author)
        content, problems = self._try(changes)
        return content, problems + overreach(author, changes, self.live(), content)

    def unwritable(self, author: Author) -> list[Problem]:
        """What would stop the author's drafts from being written, found without writing."""
        problems = []
        for draft in self.drafts(author):
            try:
                written = (draft.type, draft.id, draft.raw, draft.base)
                rehearse(self.root, self.live().types, [written])
            except (Conflict, ValueError) as error:
                key = draft.type, draft.id
                problems.append(Problem(place(*key), str(error), key=key))
        return problems

    def advice(self, author: Author) -> list[Problem]:
        """Things about the author's drafts that are allowed, but probably not meant."""
        changes = self.changes(author)
        return list(advice(changes, self._try(changes)[0], self.keep))

    def _try(self, changes: list[Change]) -> tuple[ContentSet, list[Problem]]:
        live = self.live()
        content, problems = live.patched(changes)
        touched = {c.key for c in changes}
        dependants = {u for c in changes if c.raw is None for u in live.users_of(c.type, c.id)}
        return content, problems + content.check_links(touched | dependants)

    def differences(self, author: Author) -> list[Difference]:
        live = self.live().entries
        return [
            difference(
                *change.key, entry.raw if (entry := live.get(change.key)) else None, change.raw
            )
            for change in self.changes(author)
        ]

    def revised(self, number: int) -> list[Difference]:
        """What one revision changed."""
        revision = self.store.revision(number)
        if revision is None:
            raise Rejected(f"There is no revision {number}.")
        return [difference(*change) for change in revision.changes]

    def definition(
        self, author: Author, type: str, id: str
    ) -> tuple[Definition | None, list[Problem]]:
        content, problems = self.candidate(author)
        entry = content.entries.get((type, id))
        return (entry.definition if entry else None), [p for p in problems if p.key == (type, id)]

    # --- Publishing ---------------------------------------------------------------------------

    def publish(self, author: Author, note: str = "") -> Published:
        """Validate all of an author's drafts together and write them to disk."""
        drafts = self.drafts(author)
        if not drafts:
            raise Rejected("You have no drafts to publish.")
        for draft in drafts:
            self.allow(author, draft.type, draft.id)
        _, problems = self.candidate(author)
        if problems:
            count = "1 problem" if len(problems) == 1 else f"{len(problems)} problems"
            raise Rejected(f"Not published: {count} to fix first.", problems)
        live = self.live()
        self._write([(d.type, d.id, d.raw, d.base) for d in drafts])
        records = []
        for draft in drafts:
            old = live.entries.get((draft.type, draft.id))
            records.append((draft.type, draft.id, old.raw if old else None, draft.raw))
        summary = note or ", ".join(f"{d.type} {d.id}" for d in drafts[:4])
        revision = self.store.add_revision(author.name, time.time(), summary, records)
        return Published(revision, tuple(Change(d.type, d.id, d.raw) for d in drafts))

    def undo(self, author: Author, revision_id: int | None = None) -> Published:
        """Put things back as they were before a revision, recording that as a new one."""
        revision = self._undoable(author, revision_id)
        for type, id, _, _ in revision.changes:
            self.allow(author, type, id)
        changes = [Change(type, id, before) for type, id, before, _ in revision.changes]
        content, problems = self._try(changes)
        problems += overreach(author, changes, self.live(), content)
        if problems:
            raise Rejected("Undoing that would break something else.", problems)
        self._check_untouched(revision)
        self._write(
            [(type, id, before, _mark(after)) for type, id, before, after in revision.changes]
        )
        records = [(type, id, after, before) for type, id, before, after in revision.changes]
        note = f"undo of {revision.id}: {revision.note}"
        made = self.store.add_revision(author.name, time.time(), note, records, revision.id)
        return Published(made, tuple(changes))

    def _check_untouched(self, revision: Revision) -> None:
        """Refuse to undo something that has been built on since."""
        for type, id, _, after in revision.changes:
            entry = self.live().entries.get((type, id))
            now = entry.digest if entry else None
            if now == _mark(after):
                continue
            later = next(
                (r for r in self.store.revisions(1, (type, id)) if r.id > revision.id), None
            )
            who = f"{later.author} in revision {later.id}" if later else "an edit on disk"
            raise Rejected(
                f"{type} {id} has changed since revision {revision.id}, by {who}. Nothing was "
                f"undone. Undo the later change first, or put it right with “build edit {type} "
                f"{id}”. “build history {revision.id}” shows what this one changed."
            )

    def _undoable(self, author: Author, revision_id: int | None) -> Revision:
        if revision_id is not None:
            revision = self.store.revision(revision_id)
            if revision is None:
                raise Rejected(f"There is no revision {revision_id}.")
            if revision_id in self.store.undone():
                raise Rejected(f"Revision {revision_id} has already been undone.")
            return revision
        undone = self.store.undone()
        for revision in self.store.revisions(200):
            if (
                revision.author == author.name
                and revision.undoes is None
                and revision.id not in undone
            ):
                return revision
        raise Rejected("You have published nothing that can be undone.")

    def _write(self, changes: list[tuple[str, str, Any, str | None]]) -> None:
        try:
            write(self.root, self.live().types, changes)
        except Conflict as conflict:
            type, id = conflict.key
            raise Rejected(
                f"{type} {id} has changed since you started. Nothing was published. Compare with "
                f"“build diff”, then “build keep {type} {id}” to use your version anyway or "
                f"“build discard {type} {id}” to drop it."
            ) from None
        except (ValueError, OSError) as error:
            raise Rejected(f"Nothing was published: {error}") from None

    # --- Checks -------------------------------------------------------------------------------

    def allow(self, author: Author, type: str, id: str) -> None:
        """Refuse unless this author may edit this definition."""
        if self.locked:
            raise Rejected(self.locked)
        live = self.live()
        if type not in live.types.by_name:
            known = ", ".join(live.types.by_name)
            raise Rejected(f"There is no content type called {type!r}. There are: {known}.")
        try:
            locate(self.root, live.types, type, id)
        except ValueError as error:
            raise Rejected(f"{str(error)[:1].upper()}{str(error)[1:]}.") from None
        area = id.partition(".")[0]
        if type != "area" and "." not in id:
            raise Rejected(f"Give the area too, such as quay.{id}.")
        if not author.may_edit(area):
            raise Rejected(f"You don't have permission to build in {area!r}.")
        entry = live.entries.get((type, id))
        if entry and entry.readonly:
            raise Rejected(f"{type} {id} ships with the engine and can't be edited.")

    def _unknown(self, author: Author, type: str, id: str) -> str:
        ids = [i for t, i in self.live().entries if t == type]
        ids += [d.id for d in self.drafts(author) if d.type == type and d.raw is not None]
        near = closest(id, ids)
        return f"There is no {type} called {id!r}." + (f" Did you mean {near!r}?" if near else "")


def _mark(raw: Any) -> str | None:
    """The digest of a version, or None for one that does not exist."""
    return digest(raw) if raw is not None else None
