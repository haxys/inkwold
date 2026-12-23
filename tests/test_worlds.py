"""Making a world, copying an example, and finding either again."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from engine import worlds
from engine.cli import main
from engine.content.files import load
from engine.playthrough import play
from engine.server.host import Host, HostOptions
from engine.studio.author import Author, Rejected
from engine.worlds import World, WorldError, clone, create, find
from tests.support import join
from tools.boundaries import violations


@pytest.fixture(autouse=True)
def away(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stand in an empty folder, with an empty home."""
    monkeypatch.setenv("INKWOLD_HOME", str(tmp_path / "home"))
    here = tmp_path / "here"
    here.mkdir()
    monkeypatch.chdir(here)
    return here


def run(monkeypatch: pytest.MonkeyPatch, *words: str) -> int:
    monkeypatch.setattr("sys.argv", ["inkwold", *words])
    with pytest.raises(SystemExit) as stop:
        main()
    return int(stop.value.code or 0)


def faults(world: World) -> list[str]:
    game = worlds.load(world)
    content, problems = load(game.roots, game.types, game.rules)
    return [*map(str, problems), *map(str, game.faults(content))]


# --- Making -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "folder", "title"),
    [
        ("Lyrica Online", "lyrica_online", "Lyrica Online"),
        ("LyricaOnline", "lyricaonline", "LyricaOnline"),
        ("salt-road", "salt_road", "salt-road"),
        ("my_valley", "my_valley", "My Valley"),
        ("Élan 2", "elan_2", "Élan 2"),
        ('The "Old" \\ Mill', "the_old_mill", 'The "Old" \\ Mill'),
    ],
)
def test_a_new_world_is_complete_under_any_name(
    away: Path, typed: str, folder: str, title: str
) -> None:
    world = create(typed)
    assert world.path == away / folder
    game = worlds.load(world)
    assert (game.name, game.title) == (folder, title)
    assert not faults(world)
    assert not play(
        world.path / "playthrough.txt", game, load(game.roots, game.types, game.rules)[0]
    )
    assert title in (world.path / "README.md").read_text("utf-8")
    assert "_starter" not in "".join(
        p.read_text("utf-8") for p in world.path.rglob("*.*") if p.suffix != ".pyc"
    )


@pytest.mark.parametrize("typed", ["", "9 lives", "class", "con", "日本", "../up"])
def test_names_that_cannot_work_are_refused(away: Path, typed: str) -> None:
    if typed == "../up":  # Only the letters count, so it can't lead out of the folder.
        assert create(typed).path == away / "up"
        return
    with pytest.raises(WorldError):
        create(typed)
    assert not list(away.iterdir())


def test_nothing_is_ever_written_over(away: Path) -> None:
    (away / "mine").mkdir()
    (away / "mine/diary.txt").write_text("private", "utf-8")
    with pytest.raises(WorldError, match="already"):
        create("mine")
    assert [p.name for p in (away / "mine").iterdir()] == ["diary.txt"]


@pytest.mark.parametrize("name", ["cairnhold", "dead_air", "long_ebb"])
def test_a_copy_of_an_example_works_under_a_new_name(name: str) -> None:
    source = find(name)
    copied = clone(source, "My Valley")
    game = worlds.load(copied)
    assert (game.name, game.title) == ("my_valley", "My Valley")
    assert not faults(copied)
    simulation = Host(game, HostOptions(copied.data)).simulation
    assert join(simulation).type("look")
    for path in copied.path.rglob("*.py"):
        assert f"games.{name}" not in path.read_text("utf-8")


def test_a_copy_may_keep_its_name_and_title(away: Path) -> None:
    copied = clone(find("dead_air"))
    assert copied.path == away / "dead_air"
    assert worlds.load(copied).title == "Dead Air"
    assert find("dead_air").path == copied.path


def test_a_copy_leaves_saves_behind() -> None:
    world = create("first")
    world.data.mkdir()
    (world.data / "first.db").write_text("accounts", "utf-8")
    assert not (clone(world, "second").path / "var").exists()


def test_a_made_world_keeps_to_the_layers(tmp_path: Path) -> None:
    (tmp_path / "root/engine").mkdir(parents=True)
    (tmp_path / "root/games").mkdir()
    create("mine", tmp_path / "root/games")
    assert not violations(tmp_path / "root")


# --- Finding ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "words", ["lyrica_online", "Lyrica Online", "LYRICA-online", "./lyrica_online"]
)
def test_a_world_answers_to_its_name_and_its_path(words: str) -> None:
    made = create("Lyrica Online")
    assert find(words).path.resolve() == made.path.resolve()


def test_a_world_is_found_from_anywhere_and_from_inside(
    away: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = create("mine")
    monkeypatch.chdir(tmp_path)
    assert find("mine").path == made.path
    monkeypatch.chdir(made.path)
    assert find().path == made.path
    assert find("mine").path == made.path


def test_what_is_here_comes_before_what_is_remembered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create("mine")
    (tmp_path / "there").mkdir()
    second = create("mine", tmp_path / "there")
    monkeypatch.chdir(tmp_path / "there")
    assert find("mine").path == second.path


def test_a_moved_world_is_asked_after_and_then_remembered(
    away: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    create("mine")
    shutil.move(away / "mine", tmp_path / "moved")
    with pytest.raises(WorldError, match="used to be"):
        find("mine")
    worlds.remember(find(str(tmp_path / "moved")))
    assert find("mine").path == tmp_path / "moved"


def test_a_near_miss_gets_a_suggestion() -> None:
    with pytest.raises(WorldError, match="Did you mean “cairnhold”"):
        find("carnhold")


def test_a_damaged_list_of_worlds_is_no_obstacle(tmp_path: Path) -> None:
    (tmp_path / "home").mkdir()
    (tmp_path / "home/worlds.json").write_text("[1,", "utf-8")
    create("mine")
    assert set(worlds.remembered()) == {"mine"}


# --- Opening ----------------------------------------------------------------------------------


def test_saves_go_beside_a_world_and_not_beside_an_installed_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = create("mine")
    assert made.data == made.path / "var"
    monkeypatch.setattr(worlds, "CHECKOUT", False)
    assert find("cairnhold").data == tmp_path / "home/saves"


def test_an_installed_example_cannot_be_built_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not find("dead_air").locked
    monkeypatch.setattr(worlds, "CHECKOUT", False)
    world = find("dead_air")
    host = Host(worlds.load(world), HostOptions(tmp_path / "var", locked=world.locked))
    room = next(id for kind, id in host.content.entries if kind == "room")
    with pytest.raises(Rejected, match="inkwold clone dead_air"):
        host.studio.put(Author("Ada", ("builder:*",)), "room", room, {})
    assert not create("mine").locked


def test_a_mistake_in_a_worlds_code_is_pointed_at() -> None:
    made = create("mine")
    rules = made.path / "rules.py"
    rules.write_text(rules.read_text("utf-8") + "\nboom = 1 / 0\n", "utf-8")
    with pytest.raises(WorldError, match=r"rules\.py, line \d+: ZeroDivisionError"):
        worlds.load(made)


def test_a_world_from_another_major_version_gets_a_warning() -> None:
    made = create("mine")
    assert not worlds.outgrown(made)
    mark = made.path / worlds.MARK
    mark.write_text('name = "mine"\nmade_with = "7.0.0"\n', "utf-8")
    assert "7.0.0" in worlds.outgrown(find("mine"))


# --- The command ------------------------------------------------------------------------------


def test_the_command_makes_checks_and_lists(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, "init", "Lyrica Online") == 0
    assert "inkwold serve lyrica_online" in capsys.readouterr().out
    assert run(monkeypatch, "check", "lyrica_online") == 0
    script = Path("lyrica_online/playthrough.txt")
    script.write_text("> look\nA purple cow\n", "utf-8")
    assert run(monkeypatch, "check", "lyrica_online") == 1
    assert "playthrough.txt:2: “look” should say “A purple cow”" in capsys.readouterr().out
    assert run(monkeypatch, "worlds") == 0
    listed = capsys.readouterr().out
    assert "lyrica_online:" in listed
    assert "cairnhold:" in listed
    assert run(monkeypatch, "serve", "nowhere") == 1
    assert "no world called “nowhere”" in capsys.readouterr().out
