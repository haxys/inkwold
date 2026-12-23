"""Whoever you are, you can finish Cairnhold's main story, and no way there is a slog."""

from __future__ import annotations

from statistics import mean

from tests.heroes import WAYS

ENDINGS = {
    "strength": "the lamp broken",
    "ember": "two lamps lit",
    "guile": "the light brought home",
}


def test_three_kinds_of_character_finish_in_about_the_same_time() -> None:
    took: dict[str, float] = {}
    for way, play in WAYS.items():
        heroes = [play(seed) for seed in range(4)]
        assert {hero.ending("hold.lamp") for hero in heroes} == {ENDINGS[way]}
        took[way] = mean(hero.simulation.world.tick for hero in heroes) / 60
    assert max(took.values()) < 2 * min(took.values()), took
    assert min(took.values()) > 20, f"over too soon: {took}"
