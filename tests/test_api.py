"""What a game can do through ``engine.api``, so that none has to reach past it."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from engine.api import (
    Component,
    Condition,
    Effect,
    Event,
    Line,
    RuleContext,
    View,
    World,
    begin_claim,
    passes,
    run,
)
from engine.content.files import load
from engine.simulation import Simulation
from tests.support import Typist, bench_game, join


@dataclass(slots=True)
class Wet(Component):
    by: int = 0


@dataclass(slots=True)
class Unheard(Component):
    """Nobody has registered this."""


class IsWet(Condition):
    """Someone is wet."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and ctx.actor.has(Wet)


class Soak(Effect):
    """Wet someone through."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            ctx.actor.put(Wet(3))


@dataclass(frozen=True, slots=True, kw_only=True)
class Sneezed(Event):
    kind = "sneezed"


def narrate(event: Sneezed, view: View) -> Line:
    return view.line(event, "{actor sneeze}.")


@pytest.fixture
def ada() -> Typist:
    game = bench_game()
    game.add_component("wet", Wet)
    game.add_event(Sneezed, narrate)
    game.add_condition("wet", IsWet)
    game.add_effect("soak", Soak)
    content, _ = load(game.roots, game.types, game.rules)
    return join(Simulation(game, content, seed=1))


def test_rules_are_added_like_everything_else(ada: Typist) -> None:
    world: World = ada.simulation.world
    rules, ctx = world.game.rules, world.context(ada.entity)
    assert not passes(rules.parse_conditions(["wet"]), ctx)
    run(rules.parse_effects(["soak"]), ctx)
    assert passes(rules.parse_conditions(["wet"]), ctx)


def test_a_rule_name_is_taken_once(ada: Typist) -> None:
    with pytest.raises(ValueError, match="already registered"):
        ada.simulation.world.game.add_condition("wet", IsWet)


def test_putting_a_component_replaces_the_last(ada: Typist) -> None:
    ada.entity.put(Wet(1))
    ada.entity.put(Wet(2))
    assert ada.entity.need(Wet).by == 2


def test_a_component_nobody_would_save_is_refused(ada: Typist) -> None:
    with pytest.raises(TypeError, match="add_component"):
        ada.entity.put(Unheard())


def test_a_line_knows_who_its_event_is_about(ada: Typist) -> None:
    world = ada.simulation.world
    sneeze = Sneezed(actor=ada.id, place=ada.entity.place)
    assert [line.plain for _, line in world.game.narrate(world, sneeze, [ada.entity])] == [
        "You sneeze."
    ]


def test_every_claim_that_begins_is_its_own(ada: Typist) -> None:
    world = ada.simulation.world
    one = begin_claim(world, "lied", ada.id, confidence=60)
    other = begin_claim(world, "lied", ada.id)
    assert one.id == one.root != other.id
    assert (one.confidence, one.tick, other.confidence) == (60, world.tick, 100)
