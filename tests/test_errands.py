"""Work that can be done again and again, tried out in a post office."""

from __future__ import annotations

import json
from collections.abc import Iterator
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import pytest

from engine.api import Entity, Errands, Game, Said, Settings, World
from engine.content.contentset import Change, ContentSet
from engine.content.files import load
from engine.inputs import Publish
from engine.play.projection import view
from engine.simulation import Simulation
from tests.support import Typist, join


def _greeted(world: World, event: Said) -> Iterator[tuple[str, str, int]]:
    listener = world.get(event.listener)
    if event.actor and listener and listener.proto:
        yield event.actor, listener.proto, 1


@lru_cache
def post() -> tuple[Game, ContentSet]:
    game = Game("post", "Post", Path(__file__).parent / "post", Settings("post.office"))
    game.allow_errands()
    game.add_goal("greeted", "Greet {what}.", "npc", Said, _greeted)
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return game, content


@pytest.fixture
def ada() -> Typist:
    return join(Simulation(*post(), seed=2))


def held(ada: Typist, item: str) -> list[Entity]:
    return [e for e in ada.simulation.world.items(ada.id) if e.proto == item]


def test_someone_with_work_says_what_it_is(ada: Typist) -> None:
    said = ada.type("work")
    assert "I could eat" in said
    assert "Take it on" in said
    assert "count of dogs" not in said, "that one is only for people who like dogs"
    assert not ada.entity.need(Errands).jobs


def test_with_several_on_offer_it_asks_which(ada: Typist) -> None:
    assert "work" in ada.type("accept")
    ada.type("work")
    asked = ada.type("accept")
    assert "The second post" in asked
    assert "Is it still there?" in asked
    ada.type("accept is it still there")
    ada.type("give up")
    assert not ada.entity.need(Errands).jobs, "with only one there is no need to ask"


def test_bringing_things(ada: Typist) -> None:
    ada.type("work", "accept something for the counter")
    wanted = ada.entity.need(Errands).jobs["post.fruit"].count
    ada.type("out")
    for _ in range(wanted):
        assert "Una Post" not in ada.type("look")
        ada.type("take apple")
    ada.type("in")
    assert "Crunch." in ada.type("work")
    assert not held(ada, "post.apple")
    assert ada.entity.vars["crunched"] == wanted, "each one is paid for"
    assert "I could eat" in ada.type("work"), "and there is more where that came from"


@pytest.mark.parametrize(
    "words", ["any work?", "is there any work", "ask una about work", "ask una for a job", "jobs"]
)
def test_there_are_many_ways_to_ask(ada: Typist, words: str) -> None:
    assert "I could eat" in ada.type(words)


def test_work_needs_no_name_when_there_is_only_one(ada: Typist) -> None:
    ada.type("work", "accept something for the counter")
    ada.type("abandon quest")
    assert not ada.entity.need(Errands).jobs


def test_giving_is_the_same_as_bringing(ada: Typist) -> None:
    ada.type("work", "accept something for the counter", "out")
    for _ in range(3):
        ada.type("take apple")
    assert "Crunch." in ada.type("in", "give apple to una")


def test_delivering_happens_at_the_other_end(ada: Typist) -> None:
    ada.type("work", "accept the second post")
    assert held(ada, "post.letter")
    job = ada.entity.need(Errands).jobs["post.round"]
    where = {0: ["out", "up"], 1: ["out"]}[job.task]
    who = {0: "alder", 1: "bea"}[job.task]
    assert "Deliver" in ada.type("journal")
    ada.type(*where)
    assert "takes it" in ada.type(f"give letter to {who}")
    assert held(ada, "post.stamp")
    assert not held(ada, "post.letter")


def test_going_to_see(ada: Typist) -> None:
    ada.type("work", "accept is it still there")
    ada.type("work")
    assert "post.view" in ada.entity.need(Errands).jobs, "not until they have been"
    assert "Tell Una Post" in ada.type("out", "up")
    assert "One worries" in ada.type("down", "in", "work")
    assert "still there" not in ada.type("work"), "she won't worry again for an hour"
    ada.wait(61)
    assert "sea" in ada.type("work")


def test_a_game_can_count_its_own_things(ada: Typist) -> None:
    ada.entity.vars["likes_dogs"] = True
    world = ada.simulation.world
    assert "dogs" in ada.type("work")
    ada.type("accept a count of dogs", "out")
    dog = world.spawn_npc("post.dog", "room/post.lane")
    for _ in range(2):
        world.emit(Said(actor=ada.id, place=ada.entity.place, listener=dog.id, words="Hello"))
        world.settle()
    assert "Noted." in ada.type("in", "work")


def test_never_the_same_thing_twice_running(ada: Typist) -> None:
    ada.type("work")
    errands = ada.entity.need(Errands)
    seen = []
    for _ in range(60):
        job = errands.offers["post.fruit"]
        seen.append((job.task, job.count))
        ada.type("decline something for the counter")
    assert all(a != b for a, b in pairwise(seen))
    assert len(set(seen)) == 3


def test_giving_up_costs_nothing_and_leaves_nothing(ada: Typist) -> None:
    ada.type("work", "accept the second post")
    ada.type("give up the second post")
    assert not held(ada, "post.letter")
    assert not ada.entity.need(Errands).jobs
    assert "The second post" in ada.type("work")


def test_a_lost_parcel_can_be_had_again(ada: Typist) -> None:
    """Nobody is stuck with work they can't finish."""
    ada.type("work", "accept the second post", "drop letter")
    ada.type("give up the second post")
    letters = [e for e in ada.simulation.world.of_kind("item") if e.proto == "post.letter"]
    assert not letters, "it goes back to whoever sent it"


def test_work_is_seen_where_people_look(ada: Typist) -> None:
    ada.type("work", "accept is it still there")
    world = ada.simulation.world
    panels = {p["title"]: p for p in view(world, ada.entity)["panels"]}
    assert "Is it still there?" in str(panels["Work"])
    assert "Is it still there?" in ada.type("journal")
    assert "Hill" in ada.type("hint")
    assert "The clerk is always hungry." in ada.type("out", "work")


def test_work_comes_up_in_conversation(ada: Typist) -> None:
    ada.type("talk to una")
    assert "I could eat" in ada.type("1")


def test_a_restart_changes_nothing(ada: Typist) -> None:
    ada.type("work", "accept something for the counter")
    before = json.loads(json.dumps(ada.simulation.world.snapshot()))
    again = Simulation.restore(*post(), before)
    assert again.world.entities[ada.id].need(Errands) == ada.entity.need(Errands)


def test_work_that_was_deleted_is_let_go(ada: Typist) -> None:
    ada.type("work", "accept something for the counter")
    ada.simulation.apply(Publish(changes=(("errand", "post.fruit", None),)))
    ada.type("journal", "work", "hint")
    assert "post.fruit" not in ada.entity.need(Errands).jobs


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        ({"goal": "gawp"}, "no goal called 'gawp'"),
        ({"tasks": [{"npc": "post.dog"}]}, "needs an item"),
        ({"tasks": [{"item": "post.apple", "fewest": 3, "most": 2}]}, "fewest"),
        ({"asks": ["{whatever}"]}, "nothing fills in {whatever}"),
    ],
)
def test_mistakes_are_explained(change: dict[str, object], complaint: str) -> None:
    _, content = post()
    raw = {**content.entries[("errand", "post.fruit")].raw, **change}
    changed, problems = content.patched([Change("errand", "post.fruit", raw)])
    problems += changed.check_links()
    assert any(complaint in str(p) for p in problems), problems


def test_an_offer_can_be_answered_in_the_words_it_uses(ada: Typist) -> None:
    ada.type("work")
    asked = ada.type("take it on")
    assert "The second post" in asked, "there are two, so it asks which"
    ada.type("take it on is it still there")
    assert ada.entity.need(Errands).jobs
