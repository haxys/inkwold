"""Writing single definitions back into their files without disturbing the rest."""

from __future__ import annotations

import io
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError

from engine.content.contentset import ContentTypes, digest
from engine.content.files import locate
from engine.content.problems import Key
from engine.content.yaml import dialect, dump_yaml, explained, merged, plain


class Conflict(Exception):
    """The file changed underneath an edit."""

    def __init__(self, key: Key, disk: Any) -> None:
        super().__init__(f"{key[0]} {key[1]} was changed on disk since this edit began")
        self.key = key
        self.disk = disk


def _same(one: Any, two: Any) -> bool:
    """Equal in value and in kind, so that true is not 1."""
    return digest(one) == digest(two)


def blocks_of(source: str) -> tuple[str, list[tuple[str, str]], CommentedMap]:
    """Split a file into its header and one text block per top-level key.

    Comments directly above a key travel with that key.
    """
    node = dialect().load(source)
    if node is None:
        return source, [], CommentedMap()
    if not isinstance(node, CommentedMap):
        raise ValueError("expected 'name:' keys at the top level")
    lines = source.splitlines(keepends=True)
    starts = []
    for key in node:
        start = node.lc.key(key)[0]
        while start > 0 and lines[start - 1].startswith("#"):
            start -= 1
        starts.append((str(key), start))
    first = starts[0][1] if starts else len(lines)
    blocks = []
    for index, (key, start) in enumerate(starts):
        end = starts[index + 1][1] if index + 1 < len(starts) else len(lines)
        blocks.append((key, "".join(lines[start:end])))
    return "".join(lines[:first]), blocks, node


def rewritten(block: str, key: str, raw: Any) -> str:
    """Rewrite one block, choosing the indentation style that already reproduces it."""
    body = block.rstrip("\n")
    tail = block[len(body) :] or "\n"
    chosen = dialect()
    for sequence, offset in ((4, 2), (2, 0)):
        candidate = dialect(sequence, offset)
        out = io.StringIO()
        candidate.dump(candidate.load(body), out)
        if out.getvalue().rstrip("\n") == body:
            chosen = candidate
            break
    node = chosen.load(body)
    node[key] = merged(node[key], raw)
    out = io.StringIO()
    chosen.dump(node, out)
    return out.getvalue().rstrip("\n") + tail


def edited(source: str, key: str, raw: Any) -> str:
    """The file text with one definition replaced, added, or removed (``raw`` is None)."""
    original = source
    newline = "\r\n" if "\r\n" in source else "\n"
    source = source.replace("\r\n", "\n")
    header, blocks, node = blocks_of(source)
    names = [name for name, _ in blocks]
    if raw is None:
        blocks = [(n, b) for n, b in blocks if n != key]
    elif key in names and _same(plain(node[key]), raw):
        return original
    elif key in names:
        index = names.index(key)
        blocks[index] = (key, rewritten(blocks[index][1], key, raw))
    else:
        if blocks:
            name, last = blocks[-1]
            blocks[-1] = (name, last.rstrip("\n") + "\n\n")
        elif header and not header.endswith("\n"):
            header += "\n"
        blocks.append((key, dump_yaml({key: raw})))
    result = header + "".join(block for _, block in blocks)
    if plain(dialect().load(result) or {}).get(key) != raw:
        raise ValueError(
            f"{key!r} can't be written into its file as that is laid out. Change it in the file "
            "itself, and it will be picked up"
        )
    return result.replace("\n", newline)


def disk_value(path: Path, key: str) -> Any:
    """What a definition currently says on disk, or None."""
    if not path.exists():
        return None
    try:
        node = dialect().load(path.read_text("utf-8"))
    except YAMLError as error:
        raise ValueError(
            f"{path.parent.name}/{path.name} has a mistake in it at {explained(error)}. "
            "Correct that file first."
        ) from None
    return plain(node[key]) if isinstance(node, CommentedMap) and key in node else None


def rehearse(
    root: Path, types: ContentTypes, changes: Sequence[tuple[str, str, Any, str | None]]
) -> tuple[dict[Path, str], dict[Path, bytes | None]]:
    """What :func:`write` would leave in each file, and what is there now. Writes nothing."""
    pending: dict[Path, str] = {}
    originals: dict[Path, bytes | None] = {}
    for type_name, id, raw, expected in changes:
        path, key = locate(root, types, type_name, id)
        current = disk_value(path, key)
        if (digest(current) if current is not None else None) != expected:
            raise Conflict((type_name, id), current)
        if path not in pending:
            originals[path] = path.read_bytes() if path.exists() else None
            pending[path] = (originals[path] or b"").decode("utf-8")
        pending[path] = edited(pending[path], key, raw)
    return pending, originals


def write(
    root: Path, types: ContentTypes, changes: Sequence[tuple[str, str, Any, str | None]]
) -> list[Path]:
    """Write ``(type, id, raw, expected digest)`` changes, all or nothing.

    ``expected`` is the digest the edit was based on, or None if it creates something. A
    mismatch raises :class:`Conflict` before any file is touched.
    """
    pending, originals = rehearse(root, types, changes)
    written: list[Path] = []
    try:
        for path, source in pending.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            _replace(path, source.encode("utf-8"))
            written.append(path)
    except OSError:
        for path in written:
            original = originals[path]
            if original is None:
                path.unlink(missing_ok=True)
            else:
                _replace(path, original)
        raise
    return written


def _replace(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
