"""What makes one character in Cairnhold different from the next: a past, and a devotion."""

from __future__ import annotations

import pytest

from engine.api import number
from engine.simulation import Simulation
from games.cairnhold.pasts import Past
from games.cairnhold.skills.definitions import GOOD, Learned, Perk, ceiling, skill_of
from games.cairnhold.skills.growing import level_of, practise
from tests.cairn import cairnhold
from tests.cairn_tales import skilled
from tests.walker import Walker, arrive


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(*cairnhold(), seed=1))


def heard(p: Walker) -> str:
    return "\n".join(line.plain for line in p.lines)


def work_at(p: Walker, skill: str, amount: float = 5000) -> None:
    practise(p.simulation.world, p.entity, skill, amount)
    p.wait(1)


# --- Pasts


def test_a_newcomer_hears_that_they_can_say_who_they_were(ada: Walker) -> None:
    assert "Who were you before this?" in heard(ada)


@pytest.mark.parametrize("ref", sorted(cairnhold()[1].all(Past)))
def test_a_past_is_a_head_start_and_is_chosen_once(ada: Walker, ref: str) -> None:
    past = cairnhold()[1].need(Past, ref)
    before = {name: number(ada.simulation.world, ada.entity, name) for name in past.lends}
    assert past.says in ada.type("past")
    ada.type(f"past {past.name}")
    for skill, by in past.skills.items():
        assert skill_of(ada.entity, skill) == 10 + by
    for name, more in past.lends.items():
        assert number(ada.simulation.world, ada.entity, name) >= before[name] + more
    assert level_of(ada.entity) == 1
    other = "peddler" if past.name != "peddler" else "soldier"
    assert "can't be changed now" in ada.type(f"past {other}")


def test_the_pasts_are_worth_the_same_number_of_points() -> None:
    assert {sum(p.skills.values()) for p in cairnhold()[1].all(Past).values()} == {12}


def test_ide_asks_and_edda_writes_it_down(ada: Walker) -> None:
    ada.talk("hold.ide", "You haven't asked", "I ate what I could catch", "I'll remember")
    assert "You were a poacher" in ada.type("past")
    assert "I've left a space after it" in ada.talk("hold.edda", "What have you got down")


def test_others_can_see_what_someone_was(ada: Walker) -> None:
    bea = arrive(ada.simulation, "Bea")
    bea.type("past soldier")
    assert "They were once a soldier." in ada.type("look at bea")


# --- Devotion


def test_anyone_can_be_good_at_anything_and_no_better(ada: Walker) -> None:
    ada.lines.clear()
    work_at(ada, "ways.arms")
    assert skill_of(ada.entity, "ways.arms") == GOOD
    assert "devote yourself to it" in heard(ada)
    assert "This is as good as practice makes you" in ada.type("skills arms")


def test_devotion_lifts_the_limit_for_three_skills(ada: Walker) -> None:
    assert "Get to 40" in ada.type("devote arms")
    names = ("arms", "guard", "flame", "shadow")
    skilled(ada, **dict.fromkeys(names, GOOD))
    for name in names[:3]:
        assert "You are devoted" in ada.type(f"devote {name}")
    assert "devoted to Arms, Guard and Flame" in ada.type("devote shadow")
    work_at(ada, "ways.arms", 500)
    work_at(ada, "ways.shadow", 500)
    assert skill_of(ada.entity, "ways.arms") > GOOD
    assert skill_of(ada.entity, "ways.shadow") == GOOD


def test_turning_from_a_skill_gives_back_its_perks_and_no_levels(ada: Walker) -> None:
    skilled(ada, arms=GOOD)
    ada.type("devote arms")
    work_at(ada, "ways.arms", 700)
    learned, was = ada.entity.need(Learned), level_of(ada.entity)
    reached = skill_of(ada.entity, "ways.arms")
    learned.perks += ["ways.firm_grip", "ways.last_word"]
    points = learned.points
    assert "To go ahead" in ada.type("turn from arms")
    ada.type("turn from arms for good")
    assert (skill_of(ada.entity, "ways.arms"), learned.points) == (GOOD, points + 1)
    assert learned.perks == ["ways.firm_grip"]
    ada.type("devote arms")
    work_at(ada, "ways.arms", 700)
    assert skill_of(ada.entity, "ways.arms") >= reached
    assert level_of(ada.entity) == was, "going back over old ground earns nothing"


def test_someone_who_got_further_before_there_was_a_limit_keeps_it(ada: Walker) -> None:
    skilled(ada, arms=70)
    work_at(ada, "ways.arms")
    assert skill_of(ada.entity, "ways.arms") == 70
    assert ceiling(ada.entity, "ways.arms") == GOOD


def test_the_perks_at_sixty_are_one_or_the_other(ada: Walker) -> None:
    content = cairnhold()[1]
    pairs = {ref: perk for ref, perk in content.all(Perk).items() if perk.instead_of}
    assert len(pairs) == 18
    assert all(perk.at > GOOD for perk in pairs.values())
    skilled(ada, arms=60)
    ada.entity.need(Learned).points = 2
    assert "You have learned" in ada.type("learn quick blade")
    assert "You chose Quick Blade instead" in ada.type("learn heavy hand")
