"""Players who belong together, for an evening or for good."""

from __future__ import annotations

import json

import pytest

from engine.api import Journal, companions, group_of
from engine.content.contentset import Change
from engine.inputs import Join, Leave
from engine.play.groups.roll import groups
from engine.simulation import Simulation
from tests.fair_game import build, fair, gather, news
from tests.support import Typist


def crew(*names: str) -> list[Typist]:
    """These players, with the first leading the rest."""
    everyone = gather(*names)
    for other in everyone[1:]:
        everyone[0].type(f"crew invite {other.name}")
        other.type("crew join")
    for one in everyone:
        one.lines.clear()
    return everyone


def ranks(ada: Typist, kind: str = "crew") -> dict[str, str]:
    group = group_of(ada.simulation.world, ada.entity, kind)
    return {id.removeprefix("player/"): rank for id, rank in group.ranks.items()} if group else {}


def test_asking_someone_starts_a_crew() -> None:
    ada, bram = gather("Ada", "Bram")
    assert "You aren't in a crew" in ada.type("crew")
    ada.type("crew invite bram")
    heard = news(bram)
    assert "Ada asks you to join the crew." in heard
    assert "Join the crew" in heard
    assert "You join the crew." in bram.type("crew join")
    assert "Bram joins the crew." in news(ada)
    assert ranks(ada) == {"ada": "leader", "bram": "member"}
    assert "Ada: Leader, in The Field." in bram.type("crew")


def test_nobody_joins_who_was_not_asked() -> None:
    ada, bram, cy = gather("Ada", "Bram", "Cy")
    assert "Nobody has asked you" in bram.type("crew join")
    ada.type("crew invite Bram")
    assert "Nobody has asked you" in cy.type("crew join")
    bram.wait(301)
    assert "it was a while ago" in bram.type("crew join")


def test_there_is_room_for_only_so_many() -> None:
    ada, bram, _ = crew("Ada", "Bram", "Cy")
    ada.simulation.apply(Join(name="Di"))
    assert "There are 3 of you" in bram.type("crew invite Di")


def test_two_invitations_are_told_apart() -> None:
    ada, bram, cy = gather("Ada", "Bram", "Cy")
    ada.type("crew invite Cy")
    bram.type("crew invite Cy")
    asked = cy.type("crew join")
    assert "Ada leads" in asked
    assert "Bram leads" in asked
    cy.type("crew join Bram")
    assert ranks(cy) == {"bram": "leader", "cy": "member"}


def test_what_is_said_to_the_crew_reaches_it_anywhere() -> None:
    ada, bram, cy = crew("Ada", "Bram", "Cy")
    ada.type("crew remove cy", "in")
    news(bram), news(cy)
    assert "You say to the crew: over here" in ada.type("c over here")
    assert "Ada says to the crew: over here" in news(bram)
    assert "over here" not in news(cy)


def test_a_leader_who_goes_is_followed_by_the_next() -> None:
    ada, bram, cy = crew("Ada", "Bram", "Cy")
    ada.type("crew leave")
    assert ranks(bram) == {"bram": "leader", "cy": "member"}
    assert "Bram now leads the crew." in news(cy)
    news(bram)
    cy.type("crew leave")
    assert "That is the end of the crew." in news(bram)
    assert not groups(ada.simulation.world)


def test_only_the_leader_puts_people_out() -> None:
    ada, bram, _ = crew("Ada", "Bram", "Cy")
    assert "That is for its leader" in bram.type("crew remove Cy")
    assert "You put Cy out of the crew." in ada.type("crew remove Cy")
    ada.type("crew lead Bram")
    assert ranks(ada) == {"ada": "member", "bram": "leader"}


def test_a_crew_goes_on_without_whoever_has_gone_home() -> None:
    ada, bram, cy = crew("Ada", "Bram", "Cy")
    ada.simulation.apply(Leave(player=cy.id))
    ada.wait(300)
    assert "cy" in ranks(ada), "a dropped connection costs nobody their place"
    ada.wait(400)
    assert ranks(ada) == {"ada": "leader", "bram": "member"}
    assert "Cy has been away a while, and is no longer in the crew." in news(bram)


def test_companions_are_those_who_are_here() -> None:
    ada, bram, _cy = crew("Ada", "Bram", "Cy")
    world = ada.simulation.world
    assert [world.name(e) for e in companions(world, ada.entity)] == ["Bram", "Cy"]
    bram.type("in")
    assert [world.name(e) for e in companions(world, ada.entity)] == ["Cy"]


# --- Clubs ------------------------------------------------------------------------------------


def club(*names: str) -> list[Typist]:
    everyone = gather(*names)
    everyone[0].type("club found The Pig Fanciers")
    for other in everyone[1:]:
        everyone[0].type(f"club invite {other.name}")
        other.type("club join")
    return everyone


def test_a_club_has_a_name_and_officers() -> None:
    ada, bram, cy = gather("Ada", "Bram", "Cy")
    assert "Start one with “club found”" in ada.type("club invite Bram")
    assert "3 to 30 letters" in ada.type("club found <b>")
    assert "You found The Pig Fanciers." in ada.type("club found The Pig Fanciers")
    assert "called the pig fanciers already" in bram.type("club found the pig fanciers")
    ada.type("club invite Bram")
    bram.type("club join")
    assert "leader and officers" in bram.type("club invite Cy")
    assert "You make Bram an officer" in ada.type("club officer Bram")
    bram.type("club invite Cy")
    cy.type("club join")
    assert ranks(ada, "club") == {"ada": "leader", "bram": "officer", "cy": "member"}
    assert "They belong to The Pig Fanciers." in cy.type("look at ada")


def test_a_club_outlasts_an_evening_and_leaves_word() -> None:
    ada, bram = club("Ada", "Bram")
    ada.type("club notice Pigs at noon.")
    simulation = ada.simulation
    simulation.apply(Leave(player=bram.id))
    simulation.apply(Leave(player=ada.id))
    ada.wait(700)
    bram.hear(simulation.apply(Join(name="Bram")))
    assert "The Pig Fanciers: Pigs at noon." in news(bram)
    assert "Ada: Leader, away." in bram.type("club")


def test_ending_a_club_takes_its_name() -> None:
    ada, bram = club("Ada", "Bram")
    assert "type “club disband The Pig Fanciers”" in ada.type("club disband it")
    assert "leader" in bram.type("club disband The Pig Fanciers")
    ada.type("club disband the pig fanciers")
    assert not ranks(bram, "club")


def test_someone_silenced_is_silent_here_too() -> None:
    from engine.inputs import Authorise

    ada, bram = club("Ada", "Bram")
    ada.simulation.apply(Authorise(player=ada.id, mute_minutes=5))
    news(bram)
    for words in ("club say psst", "club notice psst", "crew invite Bram"):
        assert "muted you" in ada.type(words)
    assert news(bram) == ""


# --- Quests -----------------------------------------------------------------------------------


def stage(who: Typist) -> str:
    state = who.entity.need(Journal).quests.get("fair.pig")
    return state.stage if state else ""


def begun(*names: str) -> list[Typist]:
    everyone = crew(*names)
    for one in everyone:
        one.type("in")
    everyone[0].entity.vars["heard"] = True
    everyone[0].wait(5)
    return everyone


def carrying(who: Typist) -> list[str]:
    world = who.simulation.world
    return sorted(world.name(item) for item in world.items(who.id))


def test_a_shared_stage_brings_companions_along() -> None:
    ada, bram, cy = begun("Ada", "Bram", "Cy")
    cy.wait(5)
    assert (stage(ada), stage(bram), stage(cy)) == ("lost", "lost", "lost")
    cy.type("crew leave", "out")
    for one in (bram, ada):
        one.type("out", "north")
    assert (stage(ada), stage(bram), stage(cy)) == ("found", "found", "lost")


def test_what_was_found_together_is_found_once() -> None:
    ada, bram = begun("Ada", "Bram")
    ada.wait(5)
    world = ada.simulation.world
    pen = world.room("fair.pen")
    assert pen
    for one in (ada, bram):  # Arriving in one breath, as those who follow each other do.
        world.move(one.entity, pen.id)
    ada.wait(5)
    assert (stage(ada), stage(bram)) == ("found", "found")
    held = carrying(ada) + carrying(bram)
    assert held.count("prize pig") == 1
    assert held.count("rosette") == 2


def test_each_makes_their_own_choice() -> None:
    ada, bram = begun("Ada", "Bram")
    for one in (bram, ada):
        one.type("out", "north")
    ada.entity.vars["kind"] = True
    ada.wait(5)
    assert (stage(ada), stage(bram)) == ("kept", "found")


# --- For builders -----------------------------------------------------------------------------


def test_rules_can_ask_about_groups_and_mark_them() -> None:
    ada, bram = crew("Ada", "Bram")
    world, book = ada.simulation.world, ada.simulation.world.game.rules

    def holds(rule: object) -> bool:
        return all(c.test(world.context(bram.entity)) for c in book.parse_conditions(rule))

    assert holds({"together": 2})
    assert not holds({"together": 3})
    assert holds({"in_group": "crew"})
    assert not holds({"in_group": "club"})
    assert not holds({"in_group": {"group": "crew", "flag": "pigs", "at_least": 2}})
    for _ in range(2):
        (mark,) = book.parse_effects({"mark_group": {"group": "crew", "name": "pigs", "by": 1}})
        mark.apply(world.context(ada.entity))
    assert holds({"in_group": {"group": "crew", "flag": "pigs", "at_least": 2}})


def test_a_kind_of_group_there_is_not_is_a_mistake() -> None:
    _, content = fair()
    room = {"name": "X", "description": [{"text": "x", "when": {"in_group": "gang"}}]}
    edited, _ = content.patched([Change("room", "fair.x", room)])
    assert "there is no group called 'gang'; there is club and crew" in str(edited.check_links())


def test_groups_are_saved() -> None:
    ada, _ = club("Ada", "Bram")
    ada.type("crew invite Bram")
    saved = json.loads(json.dumps(ada.simulation.world.snapshot()))
    again = Simulation.restore(*fair(), saved)
    assert again.world.digest() == ada.simulation.world.digest()


def test_a_game_without_groups_has_no_words_for_them() -> None:
    from tests.support import bench

    assert "crew" not in bench()[0].vocabulary.commands
    assert "crew invite" in build().vocabulary.commands


@pytest.mark.parametrize("words", ["crew say", "crew remove", "crew invite", "crew lead"])
def test_a_command_with_nothing_after_it_explains_itself(words: str) -> None:
    ada, _ = crew("Ada", "Bram")
    assert "Try" in ada.type(words)
