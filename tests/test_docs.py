"""The documentation is complete, and what it shows works."""

from __future__ import annotations

import asyncio
import inspect
import re
import shlex
import shutil
from functools import partial
from pathlib import Path

import pytest
from pydantic import BaseModel

import games
from engine import api
from engine.cli import build_parser
from engine.content.definitions import Help
from engine.content.files import load
from engine.content.types import Definition
from engine.game import Game, load_game
from engine.simulation import Simulation
from engine.studio.forms import form_for
from tests.docs import ROOT, Block, blocks, documents, sessions
from tests.servers import Player, service
from tests.support import join
from tools import apidoc, reference
from tools.boundaries import violations

DOCUMENTS = [d for d in documents() if d.exists()]
GAMES = ("long_ebb", "dead_air", "cairnhold")
STORIES = [
    pytest.param(document, game, role, id=f"{document.stem}-{game}-{role}")
    for document in DOCUMENTS
    for game, role in sessions(document)
]


def _said(player: Player, since: int, words: str) -> bool:
    return words in "\n".join(player.lines[since:])


def written_game(name: str, folder: Path) -> Game:
    """Make a game from the files a page shows, and load it as if it were in games/."""
    for block in blocks(ROOT / "docs/make-a-game.md"):
        if block.info.startswith(f"file={name}/"):
            path = folder / block.info.removeprefix("file=")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(block.body, "utf-8")
    games.__path__.append(str(folder))
    try:
        return load_game(name)
    finally:
        games.__path__.remove(str(folder))


def copy_of(name: str, folder: Path) -> Game:
    """A game whose content can be written to without touching the real files."""
    if name not in GAMES:
        return written_game(name, folder)
    game = load_game(name)
    if name != "long_ebb":
        return game
    from games.long_ebb import build

    shutil.copytree(game.content_root, folder / "content")
    return build(folder / "content")


@pytest.mark.parametrize(("document", "game", "role"), STORIES)
async def test_sessions_run_as_written(
    document: Path, game: str, role: str, tmp_path: Path
) -> None:
    async with service(tmp_path / "var", copy_of(game, tmp_path), speed=0.2) as world:
        grants = ("builder:*",) if role == "builder" else ()
        ada = await world.join("Ada", *grants)
        for block, step in sessions(document)[game, role]:
            await asyncio.sleep(0.17)  # As fast as the server lets anyone type.
            seen = len(ada.lines)
            await ada.send(t="line", text=step.typed)
            for expected in step.expected or ("",):
                try:
                    await ada.until(partial(_said, ada, seen, expected))
                except TimeoutError:
                    said = "\n".join(ada.lines[seen:])
                    pytest.fail(f"{block.where}: {step.typed!r} never said {expected!r}:\n{said}")


@pytest.mark.parametrize(
    "block",
    [
        pytest.param(b, id=b.where)
        for d in DOCUMENTS
        for b in blocks(d)
        if b.language == "yaml" and b.info and "file=" not in b.info
    ],
)
def test_definitions_load(block: Block, tmp_path: Path) -> None:
    from games.long_ebb import build

    game = build(tmp_path)
    shutil.copytree(load_game("long_ebb").content_root, tmp_path, dirs_exist_ok=True)
    kind = game.types.by_name[block.info]
    (tmp_path / "doc").mkdir()
    (tmp_path / "doc/area.yaml").write_text("doc:\n  name: Doc\n", "utf-8")
    body = "".join(f"  {line}\n" for line in block.body.splitlines())
    (tmp_path / "doc" / kind.file).write_text(f"example:\n{body}", "utf-8")
    _, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))


@pytest.mark.parametrize(
    "block",
    [pytest.param(b, id=b.where) for d in DOCUMENTS for b in blocks(d) if b.language == "sh"],
)
def test_shell_examples_name_real_commands(block: Block) -> None:
    for line in block.body.splitlines():
        words = shlex.split(line)
        if words[:3] == ["uv", "run", "inkwold"]:
            build_parser().parse_args(words[3:])
        elif words[:1] == ["inkwold"]:
            build_parser().parse_args(words[1:])
        elif words[:4] == ["uv", "run", "python", "-m"]:
            assert (ROOT / (words[4].replace(".", "/") + ".py")).exists(), line
        elif words and words[0].startswith("./"):
            assert (ROOT / words[0]).exists(), line
        else:
            assert not words or words[0] in {"uv", "cp", "sqlite3", "curl"}, line


def test_the_new_game_page_keeps_its_own_rules(tmp_path: Path) -> None:
    game = written_game("hothouse", tmp_path / "games")
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems
    assert not game.faults(content)
    (tmp_path / "engine").mkdir()
    assert not violations(tmp_path)
    explained = {m for topic in content.all(Help).values() for m in topic.mechanics}
    assert set(game.mechanics) == explained


def test_the_stove_in_the_new_game_burns_out(tmp_path: Path) -> None:
    game = written_game("hothouse", tmp_path / "games")
    ada = join(Simulation(game, load(game.roots, game.types, game.rules)[0]))
    assert "catches" in ada.type("light stove")
    assert "ticks in the corner" in ada.type("look")
    assert "burns out" not in ada.wait(119)
    assert "burns out" in ada.wait(1)
    assert "ticks in the corner" not in ada.type("look")


def test_links_lead_somewhere() -> None:
    broken = []
    for document in DOCUMENTS:
        for target in re.findall(r"\]\(([^)\s]+)\)", document.read_text("utf-8")):
            path = target.partition("#")[0]
            if path and "://" not in path and not (document.parent / path).exists():
                broken.append(f"{document.name}: {target}")
    assert not broken


# --- Coverage ---------------------------------------------------------------------------------


@pytest.mark.parametrize("name", GAMES)
def test_every_mechanic_has_a_help_topic(name: str) -> None:
    game = load_game(name)
    content, _ = load(game.roots, game.types, game.rules)
    explained = {m for topic in content.all(Help).values() for m in topic.mechanics}
    assert game.mechanics, "nothing is registered, so this test would prove nothing"
    assert set(game.mechanics) <= explained, "mechanics without a help topic"
    assert explained <= set(game.mechanics), "help for mechanics that do not exist"


@pytest.mark.parametrize("name", GAMES)
def test_every_command_explains_itself(name: str) -> None:
    for command in load_game(name).vocabulary.commands.values():
        assert command.help.endswith((".", "?")), command.name
        assert command.group, command.name


@pytest.mark.parametrize("name", GAMES)
def test_every_kind_of_content_and_rule_is_described(name: str) -> None:
    game = load_game(name)
    for kind in game.types.by_name.values():
        assert kind.help, kind.name
        assert kind.example, kind.name
        assert issubclass(kind.model, Definition)
    for rule in [*game.rules.conditions.values(), *game.rules.effects.values()]:
        assert (rule.__doc__ or "").strip(), rule.rule_name


@pytest.mark.parametrize("name", GAMES)
def test_every_field_a_builder_fills_in_is_explained(name: str) -> None:
    game = load_game(name)
    models: list[type[BaseModel]] = [kind.model for kind in game.types.by_name.values()]
    models += [*game.rules.conditions.values(), *game.rules.effects.values()]
    silent = [
        f"{model.__name__}: {row[0]}"
        for model in models
        for row in reference.field_rows(form_for(model))
        if not row[-1]
    ]
    assert not silent


def test_everything_in_the_api_is_explained() -> None:
    page = reference.public_api([load_game("dead_air")])
    assert not [line for line in page.splitlines() if line.endswith("|  |")]


def test_every_method_in_the_api_says_what_it_does() -> None:
    silent = [
        f"{cls.__name__}.{member.name}"
        for cls in map(partial(getattr, api), api.__all__)
        if isinstance(cls, type)
        for member in apidoc.members(cls)
        if member.callable and not inspect.getdoc(getattr(cls, member.name))
    ]
    assert not silent


def test_references_are_up_to_date() -> None:
    stale = [path.name for path, text in reference.pages().items() if _read(path) != text]
    assert not stale, "run: uv run python -m tools.reference"


def _read(path: Path) -> str:
    return path.read_text("utf-8") if path.exists() else ""
