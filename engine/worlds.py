"""Where worlds are kept: people's own folders, and the examples that come with Inkwold.

A world is a game package in a folder of its own, wherever its maker put it. It carries an
``inkwold.toml`` that says what it is called and what it was made with, and its saves are kept
beside it in ``var``. The examples are installed with the engine. They are played as they are and
copied to be changed, so that an update can never touch what somebody has built.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import keyword
import os
import re
import shutil
import string
import sys
import tomllib
import traceback
import unicodedata
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as version_of
from pathlib import Path

from engine.game import Game, installed_games
from engine.text import closest

EXAMPLES = Path(__file__).parent.parent / "games"
CHECKOUT = (EXAMPLES.parent / "pyproject.toml").exists()
"""Whether this is a working copy of Inkwold itself, where the examples are there to be edited."""
STARTER = "_starter"
MARK = "inkwold.toml"
UNTIDY = shutil.ignore_patterns("__pycache__", "*.pyc", "var", MARK)
DEVICES = {"con", "prn", "aux", "nul", *(f"{p}{n}" for p in ("com", "lpt") for n in range(1, 10))}
"""Names that Windows keeps for itself, whatever folder they are in."""


class WorldError(Exception):
    """Something about a world that its owner can put right."""


@dataclass(frozen=True, slots=True)
class World:
    """One world that can be opened."""

    name: str
    """What its package is called: ``lyrica_online``."""
    path: Path
    example: bool = False
    made_with: str = ""

    @property
    def locked(self) -> str:
        """Why nobody may build in it, or an empty string."""
        if not self.example or CHECKOUT:
            return ""
        return (
            "This is the example that comes with Inkwold, so it can't be changed. "
            f"“inkwold clone {self.name}” makes a copy of your own that can."
        )

    @property
    def data(self) -> Path:
        """Where its saves and its log go unless someone says otherwise."""
        if not self.example:
            return self.path / "var"
        return EXAMPLES.parent / "var" if CHECKOUT else home() / "saves"


def version() -> str:
    try:
        return version_of("inkwold")
    except PackageNotFoundError:
        return "0"


def home() -> Path:
    """Where Inkwold keeps what is this person's: saves of the examples, and a list of worlds."""
    if chosen := os.environ.get("INKWOLD_HOME"):
        return Path(chosen)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Inkwold"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Inkwold"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "inkwold"


# --- Names ------------------------------------------------------------------------------------


def slug(title: str) -> str:
    """A title as the name of a folder and a package: *Lyrica Online* is ``lyrica_online``."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")


def _named(title: str) -> str:
    name = slug(title)
    if not name or not name[0].isalpha():
        raise WorldError(f"“{title}” won't do as a name. Begin it with a letter from a to z.")
    if keyword.iskeyword(name) or name in DEVICES:
        raise WorldError(f"“{title}” won't do as a name, because your computer uses it already.")
    return name


def _titled(words: str) -> str:
    """How a name reads to players. Someone who typed capitals or spaces meant them."""
    return words.strip() if words != slug(words) else words.replace("_", " ").title()


# --- Finding ----------------------------------------------------------------------------------


def _at(path: Path) -> World | None:
    """The world in a folder, if there is one."""
    if (path / MARK).is_file():
        try:
            about = tomllib.loads((path / MARK).read_text("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
            raise WorldError(f"{path / MARK} can't be read: {error}") from None
        name = str(about.get("name", ""))
        if name != slug(name) or not name.isidentifier():
            raise WorldError(f"{path / MARK} needs a name in small letters, such as my_world.")
        return World(name, path, made_with=str(about.get("made_with", "")))
    if (path / "__init__.py").is_file() and (path / "content").is_dir():
        shipped = path.parent == EXAMPLES
        return World(path.name if shipped else slug(path.name), path, example=shipped)
    return None


def _book() -> Path:
    return home() / "worlds.json"


def remembered() -> dict[str, Path]:
    """Where each world that has been made or opened here was, last time."""
    try:
        listed = json.loads(_book().read_text("utf-8"))
        return {str(name): Path(path) for name, path in listed.items()}
    except OSError, ValueError, AttributeError, TypeError:
        return {}  # It is only a convenience. A folder can always be named by its path.


def remember(world: World) -> None:
    if world.example or remembered().get(world.name) == world.path:
        return
    listed = {**remembered(), world.name: world.path}
    try:
        home().mkdir(parents=True, exist_ok=True)
        fresh = _book().with_suffix(".new")
        text = json.dumps({n: str(p) for n, p in sorted(listed.items())}, indent=1)
        fresh.write_text(text + "\n", "utf-8")
        fresh.replace(_book())
    except OSError as error:
        print(f"This world's place could not be noted down, so open it by its path: {error}")


def examples() -> list[World]:
    return [World(name, EXAMPLES / name, example=True) for name in installed_games()]


def yours() -> list[World]:
    found = []
    for path in remembered().values():
        try:
            world = _at(path)
        except WorldError:
            continue
        if world:
            found.append(world)
    return found


def _is_path(words: str) -> bool:
    return words in {".", ".."} or words.startswith("~") or any(c in words for c in "/\\")


def find(words: str = "") -> World:
    """The world someone means: by path, or here, or remembered, or an example, in that order."""
    if not words:
        if world := _at(Path.cwd()):
            return world
        raise WorldError(
            "Say which world, or go to its folder first. “inkwold worlds” lists the ones there are."
        )
    if _is_path(words):
        path = Path(words).expanduser().resolve()
        if world := _at(path):
            return world
        raise WorldError(f"There is no world in {path}.")
    name, known = slug(words), remembered()
    if world := _nearby(name) or (_at(known[name]) if name in known else None):
        return world
    choices = {world.name: world for world in examples()}
    if name in choices:
        return choices[name]
    if name in known:
        raise WorldError(
            f"“{name}” used to be in {known[name]}, and isn't now. If you moved it, open "
            "it once by its path: “inkwold serve path/to/it”."
        )
    near = closest(name, [*choices, *known])
    hint = f"Did you mean “{near}”?" if near else "“inkwold worlds” lists the ones there are."
    raise WorldError(f"There is no world called “{words}”. {hint}")


def _nearby(name: str) -> World | None:
    """A world of this name in the folder one is in, whether that is it or it holds it."""
    here = Path.cwd()
    folders = [here, *sorted(path for path in here.iterdir() if path.is_dir())]
    worlds = (_at(path) for path in folders if slug(path.name) == name)
    return next(filter(None, worlds), None)


# --- Opening ----------------------------------------------------------------------------------


def load(world: World) -> Game:
    """Import a world as ``games.<name>``, wherever its folder is, and return its game."""
    package = f"games.{world.name}"
    module = sys.modules.get(package)
    if module is None or Path(str(module.__file__)).parent != world.path:
        for name in [n for n in sys.modules if n == package or n.startswith(f"{package}.")]:
            del sys.modules[name]
        spec = importlib.util.spec_from_file_location(
            package, world.path / "__init__.py", submodule_search_locations=[str(world.path)]
        )
        if spec is None or spec.loader is None:
            raise WorldError(f"There is no Python package in {world.path}.")
        module = importlib.util.module_from_spec(spec)
        sys.modules[package] = module
        try:
            spec.loader.exec_module(module)
        except Exception as error:
            del sys.modules[package]
            raise WorldError(_blame(world, error)) from error
        setattr(importlib.import_module("games"), world.name, module)
    game = getattr(module, "game", None)
    if not isinstance(game, Game):
        raise WorldError(f"{world.path / '__init__.py'} must define “game = Game(...)”.")
    return game


def _blame(world: World, error: Exception) -> str:
    """Where in someone's own files it went wrong, which is the only place they can mend it."""
    if isinstance(error, SyntaxError) and error.filename:
        return f"{error.filename}, line {error.lineno}: {error.msg}."
    frames = traceback.extract_tb(error.__traceback__)
    theirs = [f for f in frames if Path(f.filename).is_relative_to(world.path)]
    where = f"{theirs[-1].filename}, line {theirs[-1].lineno}: " if theirs else ""
    return f"{where}{type(error).__name__}: {error}"


def outgrown(world: World) -> str:
    """A warning for a world made with another major version, whose rules may no longer fit."""
    then, now = world.made_with.partition(".")[0], version().partition(".")[0]
    if world.example or not then or then == now:
        return ""
    return (
        f"This world was made with Inkwold {world.made_with}, and this is {version()}. “inkwold "
        f"check {world.name}” says what no longer fits. When all is well, change made_with in "
        f"{world.path / MARK}."
    )


# --- Making -----------------------------------------------------------------------------------


def clone(source: World, words: str = "", into: Path | None = None) -> World:
    """Copy a world into a new folder under a new name, or under its own."""
    return _copy(source, _named(words or source.name), _titled(words) if words else "", into)


def create(words: str, into: Path | None = None) -> World:
    """Make a new world, small and complete, from the starter."""
    return _copy(
        World(STARTER, EXAMPLES / STARTER, example=True), _named(words), _titled(words), into
    )


def _copy(source: World, name: str, title: str, into: Path | None) -> World:
    target = (into or Path.cwd()) / name
    if target.exists():
        raise WorldError(f"There is a {target} already. Choose another name, or move it.")
    if target.is_relative_to(source.path):
        raise WorldError("A world can't be copied into itself. Go to another folder first.")
    shutil.copytree(source.path, target, ignore=UNTIDY)
    for path in target.rglob("*.py"):
        code = path.read_text("utf-8")
        path.write_text(re.sub(rf"\bgames\.{source.name}\b", f"games.{name}", code), "utf-8")
    title = _rename(target / "__init__.py", source.name, name, title)
    guide = (EXAMPLES / STARTER / "README.md").read_text("utf-8")
    words = string.Template(guide).substitute(name=name, title=title, version=version())
    (target / "README.md").write_text(words, "utf-8")
    (target / ".gitignore").write_text("var/\n__pycache__/\n", "utf-8")
    about = f'name = "{name}"\nmade_with = "{version()}"\n'
    note = "# Inkwold knows this folder for a world by this file. It can be moved anywhere.\n"
    (target / MARK).write_text(note + about, "utf-8")
    world = World(name, target, made_with=version())
    remember(world)
    return world


def _rename(path: Path, old: str, name: str, title: str) -> str:
    """Give a copied package its own name, and a title if there is a new one. Returns the title."""
    code = path.read_text("utf-8")
    named = re.search(rf'"{re.escape(old)}",(\s*)("(?:[^"\\]|\\.)*")', code)
    if named is None:
        raise WorldError(f'{path} doesn\'t begin “Game("{old}", "Title", ...)”.')
    spoken = json.dumps(title, ensure_ascii=False) if title else named[2]
    made = f'"{name}",{named[1]}{spoken}'
    path.write_text(code[: named.start()] + made + code[named.end() :], "utf-8")
    return str(json.loads(spoken))
