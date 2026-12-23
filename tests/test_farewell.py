"""What becomes of everything a deleted character had a part in."""

from __future__ import annotations

import json

from engine.api import deeds, group_of, letters_of
from engine.inputs import Forget, Join, Leave
from engine.simulation import Simulation
from tests.fair_game import Friend, at_once, fair, gather, news
from tests.support import Typist
from tests.test_groups import club, crew, ranks
from tests.test_mail import held


def forget(who: Typist, by: Typist) -> None:
    """Delete someone, while someone else goes on playing."""
    assert isinstance(by, Friend)
    by.apply(Leave(player=who.id))
    by.apply(Forget(player=who.id))


def traces(simulation: Simulation, id: str) -> list[str]:
    """The entities and jobs that still say something about someone."""
    snapshot = simulation.world.snapshot()
    left = [key for key, body in snapshot["entities"].items() if id in json.dumps(body)]
    return left + [str(job) for job in snapshot["agenda"] if id in json.dumps(job)]


def test_they_are_gone_from_everywhere() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("take apple", "east", "send apple to Bram", "west")
    bram.type("follow ada", "deal with ada", "crew invite ada", "east", "take apple", "west")
    ada.type("write to bram hello", "home take locker", "home invite bram")
    forget(bram, by=ada)
    world = ada.simulation.world
    assert world.get(bram.id) is None
    assert traces(ada.simulation, bram.id) == []
    assert not [e for e in world.entities.values() if (e.place or "").startswith("mail/bram")]
    ada.simulation.apply(Join(name="Bram"))
    assert held(bram) == []
    assert letters_of(bram.entity) == []


def test_a_group_goes_on_without_them() -> None:
    ada, bram, cy = crew("Ada", "Bram", "Cy")
    forget(ada, by=bram)
    assert ranks(bram) == {"bram": "leader", "cy": "member"}
    assert "Ada leaves the crew." in news(cy)


def test_a_place_of_their_own_is_free_again() -> None:
    ada, bram = gather("Ada", "Bram")
    ada.type("take apple", "home take loft", "home invite bram", "up", "drop apple", "down")
    bram.type("up")
    forget(ada, by=bram)
    assert not deeds(bram.simulation.world)
    assert bram.entity.place == "room/fair.field"
    assert "Free to take" in bram.type("home")


def test_what_they_shared_with_a_club_stays_with_it() -> None:
    ada, bram, cy = club("Ada", "Bram", "Cy")
    ada.type("club officer cy", "home take loft", "home share with club")
    forget(ada, by=bram)
    (deed,) = deeds(bram.simulation.world).values()
    assert deed.owner == cy.id
    assert "is in your name now" in letters_of(cy.entity)[-1].words
    group = group_of(bram.simulation.world, bram.entity, "club")
    assert group
    assert group.leader == cy.id


def test_deleting_nobody_does_nothing() -> None:
    (ada,) = at_once(Simulation(*fair(), seed=1), "Ada")
    before = ada.simulation.world.digest()
    ada.simulation.apply(Forget(player="player/nobody"))
    ada.simulation.apply(Forget(player="room/fair.field"))
    assert ada.simulation.world.digest() == before
