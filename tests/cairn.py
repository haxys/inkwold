"""Shared helpers for playing Cairnhold in tests."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import pytest

from engine.api import Entity, Game, level, relocate, shift, task_of
from engine.content.contentset import ContentSet
from engine.content.files import load
from engine.game import load_game
from engine.simulation import Simulation
from games.cairnhold.skills.definitions import Learned, Perk
from tests.support import Typist, join

ANSWERS = {"pass.bite": "block", "pass.leap": "dodge", "pass.howl": "shove"}


@lru_cache
def cairnhold() -> tuple[Game, ContentSet]:
    game = load_game("cairnhold")
    content, problems = load(game.roots, game.types, game.rules)
    assert not problems, "\n".join(map(str, problems))
    return game, content


def begin(seed: int = 1) -> Typist:
    return join(Simulation(*cairnhold(), seed=seed))


def armed(ada: Typist) -> Typist:
    ada.type("take sword", "take shield", "take coat", "hold sword", "hold shield", "wear coat")
    return ada


def put(ada: Typist, room: str) -> None:
    world = ada.simulation.world
    place = world.room(room)
    assert place
    relocate(world, ada.entity, place)
    world.settle()


def wolf(ada: Typist) -> Entity | None:
    kind = ada.simulation.world.of_kind("npc")
    return next((e for e in kind if e.proto == "pass.wolf"), None)


def health(ada: Typist, who: Entity | None = None) -> float:
    return level(ada.simulation.world, who or ada.entity, "health")


def coming(ada: Typist) -> str:
    """The blow on its way, if any."""
    beast = wolf(ada)
    task = task_of(ada.simulation.world, beast) if beast else None
    return str(task.data["blow"]) if task and task.name == "blow" else ""


def until_blow(ada: Typist, wanted: str) -> None:
    for _ in range(400):
        ada.wait(1)
        shift(ada.simulation.world, ada.entity, "health", 100)
        if coming(ada) == wanted:
            return
    pytest.fail(f"no {wanted} came")


def fought(ada: Typist, answer: Callable[[str], str], limit: int = 400) -> tuple[bool, int, float]:
    """Fight the wolf to the end: whether they won, how long it took, and the health left."""
    ada.wait(6)
    put(ada, "pass.thicket")
    ada.type("attack wolf")
    seen = ""
    for second in range(limit):
        ada.wait(1)
        if wolf(ada) is None:
            return True, second, health(ada)
        if ada.entity.place != "room/pass.thicket":
            return False, second, 0
        blow = coming(ada)
        if blow != seen and blow and (reply := answer(blow)):
            ada.type(reply)
        seen = blow
    return False, limit, health(ada)


def learn(ada: Typist, *perks: str) -> None:
    """Make someone as good as each perk needs, and have them choose it."""
    content = ada.simulation.world.content
    learned = ada.entity.need(Learned)
    for name in perks:
        ref = name if "." in name else f"ways.{name}"
        perk = content.need(Perk, ref)
        learned.skills[perk.skill] = max(perk.at, learned.skills.get(perk.skill, 10))
        learned.points += 1
        ada.type(f"learn {perk.name}")
        assert ref in learned.perks, name
