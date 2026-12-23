"""The workshop as a builder uses it."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.content.validation import validate
from engine.content.writing import blocks_of, rewritten
from engine.content.yaml import parse_yaml, plain
from engine.game import load_game
from engine.store import Store
from engine.studio.author import Author, Rejected
from engine.studio.forms import catalogue, field_at, form_for
from engine.studio.studio import Published, Studio
from tests.support import BENCH, bench, bench_game

ADA = Author("Ada", ("builder:yard",))
BO = Author("Bo", ("builder:*",))


class Bench:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.game = bench_game(folder)
        self.content: ContentSet
        self.reload()
        self.studio = Studio(Store(":memory:"), folder, lambda: self.content)

    def reload(self) -> None:
        self.content, problems = load(self.game.roots, self.game.types, self.game.rules)
        assert not problems

    def publish(self, who: Author, note: str = "") -> Published:
        published = self.studio.publish(who, note)
        self.reload()
        return published

    def file(self, name: str) -> str:
        return (self.folder / "yard" / name).read_text("utf-8")


@pytest.fixture
def bench_studio(tmp_path: Path) -> Bench:
    shutil.copytree(BENCH, tmp_path / "content")
    return Bench(tmp_path / "content")


def test_draft_diff_publish_undo(bench_studio: Bench) -> None:
    b = bench_studio
    before = b.file("items.yaml")
    b.studio.set(ADA, "item", "yard.lamp", "description", "It is lit.")
    assert "wick" in b.content.entries[("item", "yard.lamp")].raw["description"]
    (difference,) = b.studio.differences(ADA)
    assert "-description: It has a wick." in difference.lines
    assert "+description: It is lit." in difference.lines
    b.publish(ADA, "light it")
    assert "It is lit." in b.file("items.yaml")
    assert b.studio.store.revisions()[0].author == "Ada"
    b.studio.undo(ADA)
    assert b.file("items.yaml") == before


def test_create_link_and_reject_bad_references(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.create(ADA, "room", "yard.loft", {"name": "Loft", "description": "Hay."})
    b.studio.link(ADA, "yard.shed", "up", "yard.loft", "down")
    b.studio.set(ADA, "room", "yard.loft", "stock+", "yard.nothing")
    with pytest.raises(Rejected) as refusal:
        b.studio.publish(ADA)
    assert "yard.nothing" in str(refusal.value.problems[0])
    b.studio.set(ADA, "room", "yard.loft", "stock.0", None)
    b.publish(ADA)
    assert b.content.entries[("room", "yard.shed")].raw["exits"]["up"] == "yard.loft"


def test_disk_edits_conflict_until_the_builder_decides(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "room", "yard.lane", "name", "Ada's Lane")
    path = b.folder / "yard/rooms.yaml"
    path.write_text(path.read_text("utf-8").replace("A lane.", "Muddy."), "utf-8")
    with pytest.raises(Rejected, match="has changed since you started"):
        b.studio.publish(ADA)
    assert "Muddy." in b.file("rooms.yaml")
    b.studio.rebase(ADA, "room", "yard.lane")
    b.publish(ADA)
    assert "Ada's Lane" in b.file("rooms.yaml")


def test_two_builders_do_not_overwrite_each_other(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "item", "yard.lamp", "name", "ada lamp")
    b.studio.set(BO, "item", "yard.lamp", "name", "bo lamp")
    b.publish(BO)
    with pytest.raises(Rejected, match="has changed"):
        b.studio.publish(ADA)


def test_permissions_are_scoped_by_area(bench_studio: Bench) -> None:
    b = bench_studio
    with pytest.raises(Rejected, match="permission"):
        b.studio.create(ADA, "area", "moon", {"name": "Moon"})
    b.studio.create(BO, "area", "moon", {"name": "Moon"})
    with pytest.raises(Rejected, match="can't be edited"):
        b.studio.set(BO, "help", "core.moving", "title", "x")


def test_deleting_something_in_use_is_refused(bench_studio: Bench) -> None:
    b = bench_studio
    assert "room yard.shed" in b.studio.delete(ADA, "room", "yard.cellar")
    with pytest.raises(Rejected) as refusal:
        b.studio.publish(ADA)
    assert "yard.cellar" in str(refusal.value.problems[0])


def test_undo_refuses_when_someone_has_built_on_it(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "item", "yard.lamp", "name", "one")
    first = b.publish(ADA)
    b.studio.set(BO, "item", "yard.lamp", "name", "two")
    b.publish(BO)
    with pytest.raises(Rejected, match="has changed"):
        b.studio.undo(ADA, first.revision)


def test_values_are_read_the_way_their_field_expects(bench_studio: Bench) -> None:
    parse = bench_studio.studio.parse_value
    assert parse("room", "description", "Rain: a lot of it") == "Rain: a lot of it"
    assert parse("item", "bulk", "3") == 3
    assert parse("item", "nouns", "[a, b]") == ["a", "b"]
    assert parse("item", "nouns+", "yes") == "yes"
    assert parse("quest", "stages.begin.journal", "true") == "true"


def test_every_content_type_has_a_form_and_a_valid_example() -> None:
    game, content = bench()
    for content_type in game.types.by_name.values():
        fields = form_for(content_type.model)
        assert fields
        assert not any(f.widget == "any" for f in fields if f.name not in {"at"}), content_type.name
    room = form_for(game.types.by_name["room"].model)
    way = field_at(room, ["exits", "north", "to"])
    assert way is not None
    assert way.ref == "room"
    rules = catalogue(content.book)
    assert all(entry["help"] for table in rules.values() for entry in table)


@pytest.mark.parametrize("name", ["long_ebb", "dead_air", "cairnhold"])
def test_every_example_says_what_it_means(name: str) -> None:
    game = load_game(name)
    for kind in game.types.by_name.values():
        example = parse_yaml(re.sub(r"\{\w+\}", "x.y", kind.example))
        parsed, faults = validate(kind, "x.new", example, game.rules)
        assert parsed is not None, f"{kind.name}: {faults}"


def test_an_editor_left_open_does_not_overwrite_what_came_after(bench_studio: Bench) -> None:
    b = bench_studio
    shown, seen = b.studio.raw(ADA, "item", "yard.lamp"), b.studio.base(ADA, "item", "yard.lamp")
    b.studio.set(BO, "item", "yard.lamp", "description", "Bo was careful.")
    b.publish(BO)
    b.studio.put(ADA, "item", "yard.lamp", {**shown, "name": "ada lamp"}, seen)
    with pytest.raises(Rejected, match="has changed"):
        b.studio.publish(ADA)
    assert "Bo was careful." in b.file("items.yaml")
    fresh = b.studio.base(ADA, "item", "yard.new")
    b.studio.create(BO, "item", "yard.new", {"name": "new", "description": "Bo's."})
    b.publish(BO)
    b.studio.put(ADA, "item", "yard.new", {"name": "new", "description": "Ada's."}, fresh)
    b.studio.discard(ADA, "item", "yard.lamp")
    with pytest.raises(Rejected, match="has changed"):
        b.studio.publish(ADA)


def test_linking_does_not_replace_a_way_that_is_there(bench_studio: Bench) -> None:
    b = bench_studio
    exits = b.content.entries[("room", "yard.shed")].raw["exits"]
    way = next(iter(exits))
    "yard.lane" if exits[way] != "yard.lane" else "yard.gate"
    with pytest.raises(Rejected, match="already leads to"):
        b.studio.link(
            ADA, "yard.shed", way, "yard.lane" if exits[way] != "yard.lane" else "yard.gate"
        )
    assert not b.studio.drafts(ADA)


def test_a_refused_undo_says_who_to_talk_to(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "item", "yard.lamp", "name", "one")
    first = b.publish(ADA)
    b.studio.set(BO, "item", "yard.lamp", "name", "two")
    second = b.publish(BO)
    with pytest.raises(Rejected, match=f"by Bo in revision {second.revision}"):
        b.studio.undo(ADA, first.revision)
    (change,) = b.studio.revised(first.revision)
    assert "+name: one" in change.lines


def test_a_broken_file_is_named_when_publishing_to_it(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "item", "yard.lamp", "name", "one")
    path = b.folder / "yard/items.yaml"
    path.write_text(path.read_text("utf-8") + "\noops: a: b\n", "utf-8")
    with pytest.raises(Rejected, match=r"yard/items.yaml has a mistake in it at line \d+"):
        b.studio.publish(ADA)


def test_events_are_checked_and_listed(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "room", "yard.lane", "triggers+", {"on": "movd", "do": {"tell": "hi"}})
    _, (problem,) = b.studio.candidate(ADA)
    assert "did you mean 'moved'" in problem.message
    assert "moved" in b.content.ids("event")


def test_mistakes_are_put_plainly(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.set(ADA, "item", "yard.lamp", "nouns", "scale")
    _, problems = b.studio.candidate(ADA)
    assert "expected a list, such as [scale]" in problems[0].message
    b.studio.create(ADA, "room", "yard.quarry", {"name": "Quarry", "description": "Deep."})
    with pytest.raises(Rejected, match="Did you mean"):
        b.studio.set(ADA, "room", "yard.quary", "name", "x")
    assert [e.id for e in b.studio.search(ADA, "quarry")] == ["yard.quarry"]


def test_long_text_can_be_written_anywhere_it_is_allowed() -> None:
    """Every text in every definition of a real game, however its file is laid out."""
    game = load_game("long_ebb")
    long = "Would you happen to have any blank pieces of glass going spare? " * 3 + "I heard so."
    paths: dict[Path, list[str]] = {}

    def lengthen(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: lengthen(v) for k, v in value.items()}
        if isinstance(value, list):
            return [lengthen(v) for v in value]
        return long if isinstance(value, str) and " " in value else value

    content, _ = load(game.roots, game.types, game.rules)
    for entry in content.entries.values():
        if entry.path and not entry.readonly:
            paths.setdefault(entry.path, []).append(entry.id)
    for path in paths:
        _, blocks, node = blocks_of(path.read_text("utf-8"))
        for key, block in blocks:
            wanted = lengthen(plain(node[key]))
            assert parse_yaml(rewritten(block, key, wanted))[key] == wanted, f"{path} {key}"


def test_a_failed_write_puts_back_what_it_had_written(
    bench_studio: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    b = bench_studio
    before = b.file("items.yaml"), b.file("rooms.yaml")
    b.studio.set(BO, "item", "yard.lamp", "description", "Lit.")
    b.studio.set(BO, "room", "yard.lane", "description", "Long.")
    replace, calls = os.replace, []

    def failing(source: Path, target: Path) -> None:
        calls.append(target)
        if len(calls) == 2:
            raise OSError("disk full")
        replace(source, target)

    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(Rejected, match="disk full"):
        b.studio.publish(BO)
    assert len(calls) == 3
    assert (b.file("items.yaml"), b.file("rooms.yaml")) == before
    assert len(b.studio.drafts(BO)) == 2


def test_linking_back_keeps_a_lock_that_is_there(bench_studio: Bench) -> None:
    b = bench_studio
    locked = b.content.entries[("room", "yard.shed")].raw["exits"]["down"]
    b.studio.set(BO, "room", "yard.cellar", "exits.up", None)
    assert b.studio.link(BO, "yard.cellar", "up", "yard.shed", "down") == ["yard.cellar"]
    raw = b.studio.raw(BO, "room", "yard.shed")
    assert raw["exits"]["down"] == locked
    b.studio.discard(BO)
    assert b.studio.link(BO, "yard.shed", "down", "yard.cellar", "up") == []


@pytest.mark.parametrize(
    "rule",
    [
        {"move": "moon.crater"},
        {"announce": {"text": "Boo.", "everywhere": True}},
        {"set": {"name": "x", "on": "world"}},
        {"add": {"name": "x", "on": "world"}},
        {"begin": "moon.errand"},
        {"warm": {"by": 5, "npc": "moon.man"}},
        {"after": {"minutes": 5, "do": [{"if": {"when": [], "then": [{"move": "moon.crater"}]}}]}},
    ],
)
def test_a_builder_of_one_area_cannot_reach_beyond_it(bench_studio: Bench, rule: Any) -> None:
    b = bench_studio
    b.studio.create(BO, "area", "moon", {"name": "Moon"})
    b.studio.create(BO, "room", "moon.crater", {"name": "Crater", "description": "Dust."})
    man = {"name": "Man", "description": "Pale.", "home": "moon.crater"}
    b.studio.create(BO, "npc", "moon.man", man)
    stages = {"a": {"journal": "Begun.", "ending": "done"}}
    b.studio.create(BO, "quest", "moon.errand", {"name": "E", "summary": "S", "stages": stages})
    b.publish(BO)
    trap = [{"on": "arrived", "do": [rule]}]
    b.studio.set(ADA, "room", "yard.lane", "triggers", trap)
    assert b.studio.candidate(ADA)[1], "checking says so before publishing does"
    with pytest.raises(Rejected) as refused:
        b.studio.publish(ADA)
    assert "may" in str(refused.value.problems[0])
    b.studio.set(BO, "room", "yard.lane", "triggers", trap)
    b.publish(BO)
    b.studio.discard(ADA)
    b.studio.set(ADA, "room", "yard.lane", "description", "Longer.")
    b.publish(ADA)  # What someone with wider permission put there can stay.
    b.studio.set(ADA, "room", "yard.lane", "triggers", None)
    b.publish(ADA)
    with pytest.raises(Rejected):
        b.studio.undo(ADA)


def test_a_way_into_another_area_needs_a_way_back(bench_studio: Bench) -> None:
    b = bench_studio
    b.studio.create(BO, "area", "moon", {"name": "Moon"})
    b.studio.create(BO, "room", "moon.crater", {"name": "Crater", "description": "Dust."})
    b.publish(BO)
    b.studio.set(ADA, "room", "yard.lane", "exits.up", "moon.crater")
    with pytest.raises(Rejected) as refused:
        b.studio.publish(ADA)
    assert "moon.crater" in str(refused.value.problems[0])
    b.studio.set(BO, "room", "moon.crater", "exits.down", "yard.lane")
    b.publish(BO)
    b.publish(ADA)


def test_saving_a_form_keeps_what_it_did_not_change(bench_studio: Bench) -> None:
    b = bench_studio
    raw = b.content.entries[("npc", "yard.wren")].raw
    spelt = {  # As the form sends it: every field in the schema's order, nothing shortened.
        **{k: raw[k] for k in ("name", "description", "home", "routine", "dialogue", "bonds")},
        "triggers": [
            {
                "on": "given",
                "when": [{"event": {"field": "item", "is": "yard.red_apple"}}],
                "do": [{"set": {"name": "gave_red"}}, {"say": {"text": "Oh, lovely."}}],
            },
            {
                "on": "given",
                "when": [{"event": {"field": "item", "is": "yard.green_apple"}}],
                "do": [{"set": {"name": "gave_green"}}],
            },
        ],
    }
    assert b.studio.submit(ADA, "npc", "yard.wren", spelt) is None
    assert not b.studio.drafts(ADA)
    spelt["description"] = "Counting."
    draft = b.studio.submit(ADA, "npc", "yard.wren", spelt)
    assert draft is not None
    assert draft.raw == {**raw, "description": "Counting."}
    assert list(draft.raw) == list(raw)
    (difference,) = b.studio.differences(ADA)
    assert len([x for x in difference.lines if x[0] in "+-"]) == 2


def test_checking_gives_advice_that_does_not_block(bench_studio: Bench) -> None:
    b = bench_studio
    example = parse_yaml(b.game.types.by_name["room"].example)
    b.studio.create(ADA, "room", "yard.pit", {**example, "exits": {}})
    advice = " ".join(map(str, b.studio.advice(ADA)))
    assert "no way out" in advice
    assert "nothing leads" in advice
    assert "sample" in advice
    b.publish(ADA)
    assert not b.studio.advice(ADA)
