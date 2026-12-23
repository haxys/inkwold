"""Content files: helpful errors, isolation of mistakes, and faithful write-back."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from engine.content.contentset import digest
from engine.content.definitions import Item, Room
from engine.content.files import load
from engine.content.writing import Conflict, edited, write
from engine.content.yaml import parse_yaml
from tests.support import BENCH, bench, bench_game


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    shutil.copytree(BENCH, tmp_path / "content")
    return tmp_path / "content"


def change(path: Path, old: str, new: str) -> None:
    source = path.read_text("utf-8")
    assert old in source
    path.write_text(source.replace(old, new), "utf-8", newline="\n")


def problems_after(folder: Path, old: str, new: str, file: str = "rooms.yaml") -> list[str]:
    change(folder / "yard" / file, old, new)
    game = bench_game(folder)
    _, problems = load(game.roots, game.types, game.rules)
    return [str(p) for p in problems]


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("  description: Tools and dust.", "  descripton: Tools.", "did you mean 'description'?"),
        ("north: yard.shed", "north: yard.shedd", "did you mean 'yard.shed'?"),
        ("- set: rang", "- sett: rang", "did you mean 'set'?"),
        ("when: {has: yard.lamp}", "when: {has: yard.lmap}", "did you mean 'yard.lamp'?"),
        ("  name: Shed\n", "", "required field 'name' is missing"),
        ("  description: Cold.", "  description: Cold: very", "not valid YAML"),
    ],
)
def test_errors_name_the_place_and_a_fix(folder: Path, old: str, new: str, expected: str) -> None:
    found = problems_after(folder, old, new)
    assert any(expected in p for p in found), found
    assert all("rooms.yaml:" in p for p in found)


def test_error_lines_point_at_the_mistake(folder: Path) -> None:
    found = problems_after(folder, "- set: rang", "- sett: rang")
    source = (folder / "yard/rooms.yaml").read_text("utf-8").splitlines()
    line = int(found[0].split("rooms.yaml:")[1].split(":")[0])
    assert "sett" in source[line - 1]


def test_a_broken_definition_leaves_its_neighbours_and_its_last_good_self(folder: Path) -> None:
    game = bench_game(folder)
    good, _ = load(game.roots, game.types, game.rules)
    change(folder / "yard/rooms.yaml", "  name: Shed\n", "  name: [Shed]\n")
    change(folder / "yard/rooms.yaml", "name: Lane", "name: Long Lane")
    again, problems = load(game.roots, game.types, game.rules, good)
    assert len(problems) == 1
    assert again.need(Room, "yard.shed").name == "Shed"
    assert again.need(Room, "yard.lane").name == "Long Lane"
    fresh, _ = load(game.roots, game.types, game.rules)
    assert fresh.find(Room, "yard.shed") is None


def test_an_unreadable_file_keeps_everything_it_last_held(folder: Path) -> None:
    game = bench_game(folder)
    good, _ = load(game.roots, game.types, game.rules)
    (folder / "yard/items.yaml").write_text("lamp: [", "utf-8")
    again, problems = load(game.roots, game.types, game.rules, good)
    assert problems
    assert again.all(Item).keys() == good.all(Item).keys()


def test_write_back_touches_only_the_edited_definition(folder: Path) -> None:
    game, content = bench()
    path = folder / "yard/rooms.yaml"
    before = path.read_text("utf-8")
    raw = dict(content.entries[("room", "yard.shed")].raw)
    raw["name"] = "Old Shed"
    base = content.entries[("room", "yard.shed")].digest
    write(folder, game.types, [("room", "yard.shed", raw, base)])
    after = path.read_text("utf-8")
    assert after == before.replace("name: Shed", "name: Old Shed")
    assert "# dark in here" in after
    assert "# A tiny world" in after


def test_a_change_on_disk_is_a_conflict_not_an_overwrite(folder: Path) -> None:
    game, content = bench()
    entry = content.entries[("room", "yard.lane")]
    change(folder / "yard/rooms.yaml", "description: A lane.", "description: A muddy lane.")
    with pytest.raises(Conflict):
        write(folder, game.types, [("room", "yard.lane", {**entry.raw, "name": "X"}, entry.digest)])
    assert "muddy" in (folder / "yard/rooms.yaml").read_text("utf-8")


@pytest.mark.parametrize("id", ["../x.y", "yard.", "yard.a/b", "Yard.x", "yard", "yard.x.y"])
def test_ids_cannot_leave_the_content_folder(folder: Path, id: str) -> None:
    game, _ = bench()
    with pytest.raises(ValueError, match="not a valid id"):
        write(folder, game.types, [("room", id, {"name": "x"}, None)])


words = st.text(
    st.characters(codec="utf-8", exclude_categories=["Cs", "Cc"], include_characters="\n"),
    max_size=140,
)
scalars = st.one_of(words, st.integers(-(10**6), 10**6), st.booleans(), st.none())
keys = st.from_regex(r"[a-z][a-z_ ]{0,8}[a-z]", fullmatch=True)
trees: st.SearchStrategy[Any] = st.recursive(
    scalars,
    lambda inner: st.one_of(st.lists(inner, max_size=4), st.dictionaries(keys, inner, max_size=4)),
    max_leaves=12,
)
definitions = st.dictionaries(keys, trees, min_size=1, max_size=5)

SOURCE = """# header
first:  # about first
  name: one   # aligned
  # inside
  tags: [a, b]
  text: >-
    folded over
    two lines

# before second
second:
  list:
  - x   # first item
  - y
"""


@settings(max_examples=300, deadline=None)
@given(definitions, definitions)
def test_edits_round_trip_and_leave_the_rest_alone(
    one: dict[str, Any], two: dict[str, Any]
) -> None:
    after = edited(SOURCE, "second", one)
    assert after.startswith(SOURCE[: SOURCE.index("second:")])
    assert parse_yaml(after)["second"] == one
    added = edited(after, "third", two)
    assert parse_yaml(added) == {**parse_yaml(after), "third": two}
    assert edited(added, "first", None).count("folded over") == 0
    assert parse_yaml(edited(added, "first", None)) == {"second": one, "third": two}


@given(definitions)
@example({"a_a": [""], "aa": "0\n"})
def test_unchanged_edits_change_nothing(value: dict[str, Any]) -> None:
    source = edited(SOURCE, "second", value)
    assert edited(source, "second", value) == source
    assert edited(SOURCE, "first", parse_yaml(SOURCE)["first"]) == SOURCE


def test_a_change_leaves_its_neighbours_as_they_were_written() -> None:
    source = "a:\n  do: [{tell: hi}]\n  other: [{x: 1}, {y: 2}]\n  name: b\n"
    raw = parse_yaml(source)["a"]
    assert edited(source, "a", {**raw, "name": "c"}) == source.replace("name: b", "name: c")


def test_digest_ignores_presentation() -> None:
    assert digest(parse_yaml("a: 1\nb: [2]")) == digest(parse_yaml("b:\n- 2\na: 1  # x"))


def test_conditions_accept_the_short_forms_builders_write() -> None:
    book = bench_game().rules
    bare = book.parse_conditions({"not": {"flag": "rang"}})
    spelled = book.parse_conditions([{"not": {"of": [{"flag": "rang"}]}}])
    assert bare[0].model_dump() == spelled[0].model_dump()
    listed = book.parse_conditions([{"any": [{"flag": "a"}, {"flag": "b"}]}])
    assert len(listed[0].of) == 2  # type: ignore[attr-defined]


def test_a_rule_without_a_value_can_be_a_bare_word() -> None:
    book = bench_game().rules
    assert [e.rule_name for e in book.parse_effects("vanish")] == ["vanish"]
