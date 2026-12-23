"""Enforce the layers: engine knows no game, games use only the public API, content is data."""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).parent.parent
LAYERS = (
    "text",
    "content",
    "world",
    "play",
    "inputs",
    "simulation",
    "store",
    "playthrough",
    "replay",
    "studio",
    "server",
    "worlds",
    "updating",
    "cli",
)
"""The parts of the engine, lowest first. Each may import only itself and those before it."""
APART = {"game", "api", "library", "web"}
"""``game`` plugs the layers together and ``api`` re-exports them, so both see everything.
The other two hold no Python."""
SIMULATED = ("world", "play", "content", "inputs.py", "simulation.py")
OUTSIDE = {"random", "time", "datetime", "secrets", "uuid", "threading", "asyncio", "socket"}
"""What the parts that are replayed must not use. ``world.py`` holds the one set of dice."""
INNER = {"entities", "parts", "rules", "serial"}
"""What the engine keeps for itself on things that games are handed. There is another way to each:
``world.get``, ``entity.put``, ``game.add_condition`` and ``begin_claim``."""
GENRE_WORDS = re.compile(
    r"\b(gold|coins?|hit ?points?|hp|mana|combat|weapons?|armou?r|swords?|spells?|"
    r"magicka|stamina|ember|enchant\w*|potions?|smith\w*|alchem\w*|wol(?:f|ves)|sheathe|"
    r"goblins?|dragons?|dungeons?|experience points?|xp|level up|loot|"
    r"quest ?giver|tid(?:e|es|al)|salt|radio)\b",
    re.I,
)
READ = {".py", ".js", ".html", ".css", ".yaml"}


def imports(tree: ast.AST, *, typing: bool) -> Iterator[tuple[int, str]]:
    """Every import in a module, with or without those made only for type checking."""
    for node in ast.iter_child_nodes(tree):
        if not typing and isinstance(node, ast.If) and "TYPE_CHECKING" in ast.unparse(node.test):
            continue
        if isinstance(node, ast.Import):
            yield from ((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            yield node.lineno, module
            if module == "engine":
                yield from ((node.lineno, f"engine.{alias.name}") for alias in node.names)
        else:
            yield from imports(node, typing=typing)


def reached(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """Every use of something the engine keeps for itself."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and ast.unparse(node.value) != "self":
            private = node.attr.startswith("_") and not node.attr.startswith("__")
            if private or node.attr in INNER:
                yield node.lineno, node.attr


def within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


def spoken(source: str) -> str:
    """Names in code as separate words: ``max_hp`` and ``maxHp`` both contain ``hp``."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", source.replace("_", " "))


def genre_words(root: Path) -> Iterator[str]:
    for path in sorted((root / "engine").rglob("*")):
        if path.suffix not in READ:
            continue
        for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            word = GENRE_WORDS.search(spoken(line))
            if word:
                name = path.relative_to(root).as_posix()
                yield f"{name}:{number}: genre word {word[0]!r} in the engine"


def _out_of_order(part: str, module: str) -> str:
    """What is wrong with one part of the engine importing another, if anything."""
    other = module.split(".")[1] if module.count(".") else ""
    if part in APART or other in APART or part not in LAYERS or other not in LAYERS:
        return ""
    if LAYERS.index(other) <= LAYERS.index(part):
        return ""
    return f"{part} is below {other}, so it must not import {module}"


def engine_violations(root: Path) -> Iterator[str]:
    for path in sorted((root / "engine").rglob("*.py")):
        name = path.relative_to(root).as_posix()
        part = path.relative_to(root / "engine").parts[0].removesuffix(".py")
        if part not in {*LAYERS, *APART, "__init__"}:
            yield f"{name}:1: {part} has no place in LAYERS in tools/boundaries.py"
        for line, module in imports(ast.parse(path.read_text("utf-8")), typing=False):
            if within(module, "games") or within(module, "tests") or within(module, "tools"):
                yield f"{name}:{line}: the engine must not import {module}"
            wrong = _out_of_order(part, module) if within(module, "engine") else ""
            if wrong:
                yield f"{name}:{line}: {wrong}"


def game_violations(root: Path) -> Iterator[str]:
    for path in sorted((root / "games").rglob("*.py")):
        name = path.relative_to(root).as_posix()
        parts = path.relative_to(root / "games").parts
        if "content" in parts:
            yield f"{name}:1: content folders hold data, never code"
        if len(parts) < 2:
            continue
        own = f"games.{parts[0]}"
        source = path.read_text("utf-8")
        for line, attribute in reached(ast.parse(source)):
            yield f"{name}:{line}: .{attribute} reaches past engine.api"
        for line, module in imports(ast.parse(source), typing=True):
            if module == "engine.api" and f"\nimport {module}" in f"\n{source}":
                yield f"{name}:{line}: write 'from engine.api import ...', which brings only that"
            if within(module, "engine") and module != "engine.api":
                yield f"{name}:{line}: games may import only engine.api, not {module}"
            if within(module, "games") and not within(module, own):
                yield f"{name}:{line}: games must not import each other ({module})"
            if module.startswith("."):
                yield f"{name}:{line}: use absolute imports so boundaries stay visible"
            if within(module, "importlib"):
                yield f"{name}:{line}: nobody can check a module that imports by name"
        if "__import__" in source:
            yield f"{name}:1: nobody can check a module that imports by name"


def replay_violations(root: Path) -> Iterator[str]:
    """Rules must come out the same on replay, so chance and time come only from the world."""
    ruled = [root / "games", *(root / "engine" / part for part in SIMULATED)]
    files = [f for place in ruled for f in ([place] if place.is_file() else place.rglob("*.py"))]
    for path in sorted(files):
        name = path.relative_to(root).as_posix()
        for line, module in imports(ast.parse(path.read_text("utf-8")), typing=False):
            if module.partition(".")[0] in OUTSIDE and name != "engine/world/world.py":
                wrong = f"{module} would differ on replay; use world.rng and world.tick"
                yield f"{name}:{line}: {wrong}"


def violations(root: Path = ROOT) -> list[str]:
    return [
        *engine_violations(root),
        *genre_words(root),
        *game_violations(root),
        *replay_violations(root),
    ]


def main() -> int:
    found = violations()
    print("\n".join(found) if found else "Layer boundaries hold.")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main())
