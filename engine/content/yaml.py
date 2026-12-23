"""The YAML that builders write: reading it strictly, and writing it readably."""

from __future__ import annotations

import io
import re
from collections.abc import Sequence
from typing import Any, cast

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import MarkedYAMLError, YAMLError
from ruamel.yaml.events import AliasEvent, CollectionEndEvent, CollectionStartEvent
from ruamel.yaml.scalarstring import FoldedScalarString, LiteralScalarString

MAX_DEPTH = 40
"""How deeply lists and mappings may be nested."""


def dialect(sequence: int = 4, offset: int = 2) -> YAML:
    """A parser and writer that keeps comments, quotes and long lines as they are."""
    yaml = YAML()
    yaml.width = 4096
    yaml.preserve_quotes = True
    yaml.brace_single_entry_mapping_in_flow_sequence = True
    yaml.indent(mapping=2, sequence=sequence, offset=offset)
    return yaml


def plain(value: Any) -> Any:
    """Strip YAML presentation, leaving ordinary Python data."""
    if isinstance(value, dict):
        return {(str(k) if isinstance(k, str) else k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, str):
        return str(value)
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    return str(value)


def parse_yaml(source: str) -> Any:
    """Parse YAML typed by a builder. Raises ``ValueError`` with a readable message."""
    depth = 0
    try:
        for event in dialect().parse(source):
            if isinstance(event, AliasEvent):
                # A few nested aliases can stand for more text than there is memory.
                raise ValueError("repeat the text; '*' references are not allowed here")
            depth += isinstance(event, CollectionStartEvent)
            depth -= isinstance(event, CollectionEndEvent)
            if depth > MAX_DEPTH:
                raise ValueError("this is nested too deeply")
        return plain(dialect().load(source))
    except YAMLError as error:
        raise ValueError(explained(error)) from None


def dump_yaml(raw: Any) -> str:
    """Data as a builder would write it."""
    out = io.StringIO()
    dialect().dump(dressed(raw), out)
    return out.getvalue()


def explained(error: YAMLError) -> str:
    """Where a mistake is, and what it is."""
    if isinstance(error, MarkedYAMLError) and error.problem_mark:
        mark = error.problem_mark
        if "'\\t'" in str(error.problem):
            where = f"line {mark.line + 1}, column {mark.column + 1}"
            return f"{where}: there is a tab here. Indent with spaces instead"
        return f"line {mark.line + 1}, column {mark.column + 1}: {error.problem}"
    return str(error).splitlines()[0]


def dressed(value: Any, inline: bool = False) -> Any:
    """Give plain data a readable YAML presentation.

    ``inline`` is for what goes inside ``{...}`` or ``[...]``, which has no room for blocks.
    """
    if isinstance(value, dict):
        out = CommentedMap()
        for key, item in value.items():
            out[key] = dressed(item, inline)
        return out
    if isinstance(value, (list, tuple)):
        seq = CommentedSeq(dressed(v, inline) for v in value)
        if value and all(not isinstance(v, (dict, list, str)) for v in value):
            seq.fa.set_flow_style()
        return seq
    if isinstance(value, str) and not inline:
        return _dress_text(value)
    return value


def _dress_text(value: str) -> str:
    simple = value == value.strip() and "\t" not in value and value.isprintable()
    if "\n" in value and not value.endswith("\n\n") and not value.startswith((" ", "\n")):
        lines = value.split("\n")
        if all(line == line.rstrip() and line.isprintable() for line in lines):
            return cast(str, LiteralScalarString(value))
    if simple and len(value) > 88 and "  " not in value:
        folded = FoldedScalarString(value)
        positions, column = [], 0
        for match in re.finditer(r"\S+", value):
            if column + len(match[0]) > 88 and match.start():
                positions.append(match.start() - 1)
                column = 0
            column += len(match[0]) + 1
        folded.fold_pos = positions
        return cast(str, folded)
    return value


def merged(node: Any, new: Any, inline: bool = False) -> Any:
    """Change ``node`` into ``new``, keeping the presentation of whatever is unchanged."""
    if plain(node) == new and type(plain(node)) is type(new):
        return node
    if isinstance(node, (CommentedMap, CommentedSeq)):
        inline = inline or bool(node.fa.flow_style())
    if isinstance(node, CommentedMap) and isinstance(new, dict):
        for key in [k for k in node if k not in new]:
            del node[key]
        for key, value in new.items():
            old = key in node
            node[key] = merged(node[key], value, inline) if old else dressed(value, inline)
        return node
    if isinstance(node, CommentedSeq) and isinstance(new, list):
        while len(node) > len(new):
            del node[-1]
        for index, value in enumerate(new):
            if index < len(node):
                node[index] = merged(node[index], value, inline)
            else:
                node.append(dressed(value, inline))
        return node
    return dressed(new, inline)


def line_of(node: Any, spot: Sequence[str | int], fallback: int) -> int:
    """The line of the deepest part of ``spot`` present in a parsed node."""
    line = fallback
    for step in spot:
        try:
            if isinstance(node, CommentedMap) and step in node:
                line = node.lc.key(step)[0] + 1
            elif isinstance(node, CommentedSeq) and isinstance(step, int) and step < len(node):
                line = node.lc.item(step)[0] + 1
            else:
                continue
            node = node[step]
        except AttributeError, KeyError, TypeError:
            break
    return line
