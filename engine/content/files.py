"""Reading content files, and writing single definitions back without disturbing the rest.

Layout: ``<root>/<area>/<type file>``, each file a mapping of short key to definition. The
definition ``quay.steps`` of type ``room`` is the key ``steps`` in ``quay/rooms.yaml``. An
area's own definition is the key matching its folder in ``<area>/area.yaml``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import MarkedYAMLError, YAMLError

from engine.content.contentset import ContentSet, ContentTypes, Entry
from engine.content.problems import Key, Problem, place
from engine.content.rules import RuleBook
from engine.content.types import ContentType
from engine.content.validation import validate
from engine.content.yaml import dialect, line_of, plain
from engine.text import near_miss

SLUG = re.compile(r"[a-z][a-z0-9_]*")
MAX_FILE_BYTES = 2_000_000


@dataclass(frozen=True, slots=True)
class Root:
    """A folder of content. Read-only roots ship with the engine and cannot be edited."""

    path: Path
    readonly: bool = False


def definition_id(area: str, type_name: str, key: str) -> str:
    return area if type_name == "area" else f"{area}.{key}"


def locate(root: Path, types: ContentTypes, type_name: str, id: str) -> tuple[Path, str]:
    """The file and key that hold a definition. Refuses ids that could escape the root."""
    area, _, key = id.partition(".")
    if type_name == "area":
        key = key or area
    if not SLUG.fullmatch(area) or not SLUG.fullmatch(key):
        if type_name == "area":
            raise ValueError(f"{id!r} is not a valid id; an area's is one word of a-z, 0-9 and _")
        raise ValueError(f"{id!r} is not a valid id; use area.name with a-z, 0-9 and _")
    return root / area / types.by_name[type_name].file, key


@dataclass(frozen=True, slots=True)
class Source:
    """A content file: whose area it is in, and what type of definition it holds."""

    path: Path
    area: str
    type: ContentType
    readonly: bool = False

    def holds(self, key: Key) -> bool:
        """Whether a definition belongs in this file."""
        return key[0] == self.type.name and key[1].partition(".")[0] == self.area

    def fault(self, message: str, line: int = 1) -> Problem:
        """Something wrong with the file as a whole."""
        return Problem(f"{self.area}/{self.path.name}", message, self.path, line)


def read_file(source: Source, book: RuleBook) -> tuple[list[Entry], list[Problem]]:
    """Load one file. A broken definition is reported; its neighbours still load."""
    try:
        node = _parsed(source.path)
    except MarkedYAMLError as error:
        mark = error.problem_mark or error.context_mark
        hint = "check indentation, and quote text containing ': ' or starting with a symbol"
        fault = f"not valid YAML: {error.problem}; {hint}"
        return [], [source.fault(fault, mark.line + 1 if mark else 1)]
    except (YAMLError, UnicodeDecodeError, OSError) as error:
        return [], [source.fault(f"cannot be read: {error}")]
    except ValueError as error:
        return [], [source.fault(str(error))]
    entries: list[Entry] = []
    problems: list[Problem] = []
    for key in node:
        entry, faults = _read_definition(source, book, node, key)
        problems += faults
        entries += [entry] if entry else []
    return entries, problems


def _parsed(path: Path) -> CommentedMap:
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"file is over {MAX_FILE_BYTES} bytes; split it")
    node = dialect().load(path.read_text("utf-8"))
    if node is not None and not isinstance(node, CommentedMap):
        raise ValueError("expected 'name:' keys at the top level")
    return node or CommentedMap()


def _read_definition(
    source: Source, book: RuleBook, node: CommentedMap, key: Any
) -> tuple[Entry | None, list[Problem]]:
    """One definition from a file, or what is wrong with it."""
    kind, area, path, line = source.type.name, source.area, source.path, node.lc.key(key)[0] + 1
    if not isinstance(key, str) or not SLUG.fullmatch(key):
        message = "use only a-z, 0-9 and _ in keys"
        return None, [Problem(f"{kind} {key!r}", message, path, line)]
    if kind == "area" and key != area:
        message = f"the key must match the folder name; rename it to {area!r}"
        return None, [Problem(f"area {key}", message, path, line)]
    id, raw = definition_id(area, kind, key), plain(node[key])
    definition, faults = validate(source.type, id, raw, book)
    problems = [
        Problem(
            place(kind, id, spot),
            message,
            path,
            line_of(node[key], spot, line),
            (kind, id),
            fatal=definition is None,
        )
        for spot, message in faults
    ]
    if definition is None:
        return None, problems
    return Entry(kind, id, raw, definition, path, line, source.readonly), problems


def content_files(roots: Iterable[Root], types: ContentTypes) -> dict[Path, Source]:
    """Every content file there is, by its path."""
    by_file = {content_type.file: content_type for content_type in types.by_name.values()}
    return {
        path: Source(path, folder.name, by_file[path.name], root.readonly)
        for root in roots
        if root.path.is_dir()
        for folder in sorted(root.path.iterdir())
        if folder.is_dir() and SLUG.fullmatch(folder.name)
        for path in sorted(folder.glob("*.yaml"))
        if path.name in by_file
    }


def _unread(roots: Iterable[Root], types: ContentTypes) -> Iterator[Problem]:
    """YAML files in area folders that no content type claims. Their contents would be missed."""
    names = [t.file for t in types.by_name.values()]
    for root in roots:
        for path in sorted(root.path.glob("*/*.y*ml")):
            if SLUG.fullmatch(path.parent.name) and path.name not in names:
                where = f"{path.parent.name}/{path.name}"
                message = f"nothing reads a file with this name{near_miss(path.name, names)}"
                yield Problem(where, message, path, 1, fatal=False)


def load(
    roots: Sequence[Root],
    types: ContentTypes,
    book: RuleBook,
    previous: ContentSet | None = None,
) -> tuple[ContentSet, list[Problem]]:
    """Load every root. Where something is broken, keep its last good version if there is one."""
    entries: dict[Key, Entry] = {}
    problems: list[Problem] = []
    unusable: set[Key] = set()
    unreadable: list[Source] = []
    for source in content_files(roots, types).values():
        loaded, faults = read_file(source, book)
        problems += faults
        for entry in loaded:
            if (other := entries.setdefault(entry.key, entry)) is not entry:
                message = f"already defined in {other.path}"
                problems.append(Problem(place(*entry.key), message, entry.path, entry.line))
        broken = {fault.key for fault in faults if fault.fatal and fault.key}
        unusable |= broken
        if lost := not loaded and any(fault.key is None and fault.fatal for fault in faults):
            unreadable.append(source)
        for key, old in previous.entries.items() if previous else ():
            if source.holds(key) and (lost or key in broken):
                entries.setdefault(key, old)
    result = ContentSet(types, book, MappingProxyType(entries))
    problems += _unread(roots, types)

    def broken_already(key: Key) -> bool:
        return key in unusable or any(source.holds(key) for source in unreadable)

    return result, problems + result.check_links(broken=broken_already)
