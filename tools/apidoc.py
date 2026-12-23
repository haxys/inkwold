"""Read signatures and docstrings out of the engine for the API reference.

Python drops the strings written under attributes and type aliases, so this reads source.
"""

from __future__ import annotations

import ast
import inspect
import re
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

ENGINE = Path(__file__).parent.parent / "engine"


@dataclass(frozen=True, slots=True)
class Member:
    """An attribute, property or method, as a reader would use it."""

    name: str
    signature: str
    doc: str
    callable: bool


def plain(doc: str | None) -> str:
    """A docstring as Markdown on one line."""
    text = re.sub(r":\w+:`~?([^`]+)`", r"`\1`", doc or "").replace("``", "`")
    return " ".join(text.split())


def signature(function: ast.FunctionDef) -> str:
    """``name(arguments) -> result``, without ``self``."""
    given = ast.unparse(function.args)
    given = re.sub(r"^(self|cls)(, )?(/, )?", "", given)
    generic = (
        f"[{', '.join(map(ast.unparse, function.type_params))}]" if function.type_params else ""
    )
    result = f" -> {ast.unparse(function.returns)}" if function.returns else ""
    return f"{function.name}{generic}({given}){result}"


def _followed(body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, str]]:
    """Each statement with the string written under it."""
    for index, node in enumerate(body):
        after = body[index + 1] if index + 1 < len(body) else None
        said = isinstance(after, ast.Expr) and isinstance(after.value, ast.Constant)
        text = after.value.value if said else ""  # type: ignore[union-attr]
        yield node, text if isinstance(text, str) else ""


def _parsed(thing: Any) -> ast.stmt:
    return ast.parse(textwrap.dedent(inspect.getsource(thing))).body[0]


def function(thing: Any) -> str:
    node = _parsed(thing)
    assert isinstance(node, ast.FunctionDef)
    return signature(node)


def members(cls: type) -> list[Member]:
    """The public members a class defines itself, fields first."""
    tree = _parsed(cls)
    assert isinstance(tree, ast.ClassDef)
    fields, methods = [], []
    for node, under in _followed(tree.body):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            name = node.target.id
            value = f" = {ast.unparse(node.value)}" if node.value else ""
            shown = re.sub(r" = field\(default_factory=(\w+)\)", r" = \1()", value)
            described = _field_description(node.value)
            sign = f"{name}: {ast.unparse(node.annotation)}{'' if 'Field(' in shown else shown}"
            fields.append(Member(name, sign, plain(under or described), callable=False))
        elif isinstance(node, ast.FunctionDef):
            doc = plain(ast.get_docstring(node))
            marks = {ast.unparse(d) for d in node.decorator_list}
            if marks & {"property", "cached_property"}:
                result = ast.unparse(node.returns) if node.returns else "Any"
                fields.append(Member(node.name, f"{node.name}: {result}", doc, callable=False))
            else:
                methods.append(Member(node.name, signature(node), doc, callable=True))
    return [m for m in fields + methods if not m.name.startswith("_") and m.name != "model_config"]


def _field_description(value: ast.expr | None) -> str:
    """What ``Field(description=...)`` says."""
    if isinstance(value, ast.Call):
        for keyword in value.keywords:
            if keyword.arg == "description" and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
    return ""


@lru_cache
def aliases() -> dict[str, tuple[str, str]]:
    """Every documented type alias in the engine: ``name -> (definition, meaning)``."""
    found = {}
    for path in sorted(ENGINE.rglob("*.py")):
        for node, under in _followed(ast.parse(path.read_text("utf-8")).body):
            if isinstance(node, ast.TypeAlias):
                name, value = node.name.id, node.value
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                name, value = node.targets[0].id, node.value
            else:
                continue
            if under and not name.isupper():
                if isinstance(value, ast.Subscript) and ast.unparse(value.value) == "Annotated":
                    assert isinstance(value.slice, ast.Tuple)
                    value = value.slice.elts[0]  # The rest is how it is validated.
                found[name] = ast.unparse(value), plain(under)
    return found
