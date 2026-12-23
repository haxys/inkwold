"""Cairnhold's stories: every ending can be reached, and what is chosen shows afterwards."""

from __future__ import annotations

from pathlib import Path

import pytest

import games.cairnhold as cairnhold_game
from engine.api import Allegiance, Faction, Property, deeds, level, shift
from engine.content.definitions import Item, Npc, Room
from engine.play.property import Deed
from engine.simulation import Simulation
from engine.world.names import npc_id
from games.cairnhold.gathering import Source
from games.cairnhold.purse import silver_of
from games.cairnhold.skills.definitions import Learned
from games.cairnhold.vitals.creatures import Foe
from games.cairnhold.vitals.falling import hurt
from games.cairnhold.wrought import Made
from tests.cairn import cairnhold, put
from tests.cairn_tales import creatures, fell, skilled, story
from tests.farther_tales import STORIES
from tests.walker import Stuck, Walker, arrive, endings


@pytest.fixture
def ada() -> Walker:
    return arrive(Simulation(*cairnhold(), seed=1))


# --- The lamp ---------------------------------------------------------------------------------


def climb(p: Walker) -> None:
    p.wait(6)
    p.talk("hold.wenna", "I do want something", "Why is it getting lower?", "Then I'll look.")
    p.go("hold.records")
    p.type("read ledger")
    assert p.stage("hold.lamp") == "climb"
    p.go("heights.bridge")
    assert "bridge is shut" in p.type("north")
    fell(p, "heights.brute")
    p.go("heights.hall")
    assert "hands out" in p.type("up")
    fell(p, "heights.guest")
    fell(p, "heights.guest")
    p.go("heights.lantern")
    assert p.stage("hold.lamp") == "meet"


@story("hold.lamp", "the lamp broken")
def _broken(p: Walker) -> None:
    climb(p)
    p.talk("heights.hallin", "Not exactly", "The cold", "Your lamp is starving", "Stand back")
    assert "Break" not in str(p.type("break lamp"))
    assert p.stage("hold.lamp") == "meet", "the lamp must be fought for"
    fell(p, "heights.warden")
    p.type("break lamp")
    assert "isn't here" in p.type("talk to hallin") or p.stage("hold.lamp") == "broke"
    p.go("hold.tower")
    p.talk("hold.wenna", "She's gone.")
    assert "glass sword" in p.type("inventory")


@story("hold.lamp", "two lamps lit")
def _fed(p: Walker) -> None:
    climb(p)
    p.talk("heights.hallin", "We should have", "The cold", "Could I fill it", "I'll feed")
    p.type("feed lamp")
    assert p.stage("hold.lamp") == "meet", "it takes some skill"
    skilled(p, warding=32)
    p.entity.need(Learned).grown["ember"] = 3
    shift(p.simulation.world, p.entity, "ember", -50)
    assert "130 Ember" in p.type("feed lamp")
    p.wait(60)
    p.type("feed lamp")
    p.go("hold.tower")
    p.talk("hold.wenna", "All of it.")
    assert "lantern staff" in p.type("inventory")


@story("hold.lamp", "the light brought home")
def _brought(p: Walker) -> None:
    climb(p)
    skilled(p, trade=24)
    p.talk("heights.hallin", "Not exactly", "The cold", "Come down with me", "(Trade)")
    p.go("hold.tower")
    p.talk("hold.wenna", "Will she be all right?")
    assert "shawl" in p.type("inventory")


# --- The rest ---------------------------------------------------------------------------------


@story("hold.scratches", "a quiet night")
def _scratches(p: Walker) -> None:
    p.type("talk to ide", "1", "1", "2", "take sword", "take coat", "hold sword", "wear coat")
    assert p.stage("hold.scratches") == "hunt"
    p.go("pass.thicket")
    fell(p, "pass.wolf")
    p.talk("hold.ide", "")


def _masterpiece(p: Walker) -> None:
    world = p.simulation.world
    sword = world.spawn("craft.iron_sword", p.id)
    sword.put(Made(grade=2, maker=p.name))


def _proof(p: Walker) -> None:
    p.talk("hold.pell", "Is this about", "I'll make you")
    with pytest.raises(Stuck):
        p.talk("hold.pell", "Here.")


@story("hold.proof", "a borrowed proof")
def _borrowed(p: Walker) -> None:
    _proof(p)
    _masterpiece(p)
    p.talk("hold.pell", "Here. It's good work.")
    assert "iron sword" not in p.type("inventory")


@story("hold.proof", "an honest proof")
def _honest(p: Walker) -> None:
    _proof(p)
    skilled(p, smithing=24)
    p.talk("hold.pell", "(Smithing)")


def _verses(p: Walker) -> None:
    p.talk("hold.lio", "What's it about?", "I'll ask them.")
    p.talk("hold.osk", "Lio says")
    p.talk("wood.sef", "Lio asked")
    p.talk("fen.teal", "Go on", "I'm sorry")
    p.talk("fen.teal", "Lio says")


@story("hold.song", "sung true")
def _true(p: Walker) -> None:
    _verses(p)
    p.talk("hold.lio", "Sing it as it happened")
    assert "healer's chain" in p.type("inventory")


@story("hold.song", "sung kindly")
def _kindly(p: Walker) -> None:
    _verses(p)
    p.talk("hold.lio", "Sing that they went back")


def _box(p: Walker) -> None:
    p.talk("hold.corvin", "You keep looking", "I'll fetch it.")
    p.go("wood.oak")
    p.wait(6)
    p.type("north")
    assert "not yours" in p.type("take strongbox")
    for _ in range(2):
        fell(p, "wood.thief")
    p.type("take strongbox")
    assert p.stage("wood.strongbox") == "decide"


@story("wood.strongbox", "returned shut")
def _shut(p: Walker) -> None:
    _box(p)
    p.talk("hold.corvin", "I have your box.")


@story("wood.strongbox", "a secret kept")
def _secret(p: Walker) -> None:
    _box(p)
    skilled(p, shadow=20)
    assert "forgotten" in p.type("pick lock")
    p.talk("hold.corvin", "I have your box. I looked")


@story("wood.strongbox", "kept")
def _kept(p: Walker) -> None:
    _box(p)
    before = silver_of(p.entity)
    p.talk("hold.corvin", "The camp was empty")
    assert silver_of(p.entity) == before + 130


def _seek_dace(p: Walker) -> None:
    p.talk("hold.brand", "Whose seat", "I'll go in")
    p.talk("mine.dace", "He thinks", "The silver.", "I'll think")
    assert p.stage("mine.dace") == "say"


@story("mine.dace", "the mine opened")
def _opened(p: Walker) -> None:
    _seek_dace(p)
    p.talk("hold.brand", "They're alive. They've")


@story("mine.dace", "a quiet seam")
def _seam(p: Walker) -> None:
    _seek_dace(p)
    p.talk("hold.brand", "They're alive. There's")


def _find_ring(p: Walker) -> None:
    p.talk("fen.teal", "Go on", "I'll find the ring")
    p.talk("hold.ott", "It came off")
    assert p.stage("fen.ring") == "return"


@story("fen.ring", "what he had he keeps")
def _return(p: Walker) -> None:
    _find_ring(p)
    p.go("fen.chamber")
    p.type("put ring back")
    p.talk("fen.teal", "He has his ring")


@story("fen.ring", "a cold bargain")
def _sold(p: Walker) -> None:
    _find_ring(p)
    p.talk("hold.corvin", "What would you give", "Done.")


def test_every_ending_has_a_story() -> None:
    assert set(STORIES) == endings(Simulation(*cairnhold(), seed=1))


@pytest.mark.parametrize("which", STORIES, ids=lambda w: f"{w[0]}: {w[1]}")
def test_every_ending_can_be_reached(ada: Walker, which: tuple[str, str]) -> None:
    STORIES[which](ada)
    assert ada.ending(which[0]) == which[1]
    assert which[1] in ada.type("journal")


# --- What the valley must have ----------------------------------------------------------------


def test_the_bridge_can_be_crossed_unseen(ada: Walker) -> None:
    ada.wait(6)
    skilled(ada, shadow=100)
    for _ in range(20):
        ada.type("sneak")
        put(ada, "heights.bridge")
        if "Snowfield" in ada.type("north"):
            return
        put(ada, "hold.hearth")
        ada.type("sneak")
        ada.wait(12)
    pytest.fail("nobody that good should be seen every time")


def test_the_warden_leaves_with_whoever_woke_it(ada: Walker) -> None:
    climb(ada)
    ada.talk("heights.hallin", "Not exactly", "The cold", "Your lamp is starving", "Stand back")
    assert creatures(ada, "heights.warden")
    put(ada, "hold.hearth")
    ada.wait(6)
    assert not creatures(ada, "heights.warden")
    put(ada, "heights.lantern")
    ada.talk("heights.hallin", "Your lamp is starving", "Stand back")
    assert len(creatures(ada, "heights.warden")) == 1


def test_everyone_sees_the_ending_they_chose(ada: Walker) -> None:
    """What one player did to the lamp is not done to anybody else's."""
    _brought(ada)
    ben = arrive(ada.simulation, "Ben")
    put(ada, "heights.lantern")
    put(ben, "heights.lantern")
    assert "Hallin" not in ada.type("look").replace("Hallin's", "")
    assert "Hallin" in ben.type("look")


def test_the_whole_valley_can_be_walked(ada: Walker) -> None:
    """Every room can be reached on foot, by someone with a key to it."""
    fell_once = False
    world = ada.simulation.world
    homes = {faction.area: ref for ref, faction in world.content.all(Faction).items()}
    deeds(world).update({id: Deed(ada.id) for id in world.content.all(Property)})
    for ref in ada.simulation.world.content.all(Room):
        for _ in range(3):
            try:
                if home := homes.get(ref.partition(".")[0]):
                    ada.entity.put(Allegiance({home: 500}, home))
                if ref.startswith(("heights", "moor")) and not fell_once:
                    ada.go("heights.bridge")
                    fell(ada, "heights.brute")
                    fell_once = True
                if ref == "deep.seat":
                    ada.go("deep.works")
                    fell(ada, "deep.digger")
                if ref in ("heights.stair", "heights.lantern"):
                    ada.go("heights.hall")
                    for guest in creatures(ada, "heights.guest"):
                        hurt(ada.simulation.world, guest, 9999, ada.entity)
                    ada.simulation.world.settle()
                ada.go(ref)
                break
            except Stuck, AssertionError:
                put(ada, "hold.hearth")
        level_now = level(ada.simulation.world, ada.entity, "health")
        shift(ada.simulation.world, ada.entity, "health", 200 - level_now)
        assert ada.place == ref, ref


def test_everything_can_be_had_somewhere(ada: Walker) -> None:
    """No recipe, relic or story needs a thing that nobody can come by."""
    content = ada.simulation.world.content
    files = Path(cairnhold_game.__file__).parent.rglob("*.yaml")
    text = "\n".join(f.read_text("utf-8") for f in files if f.name != "items.yaml")
    brewed = {"craft.potion", "craft.venom"}
    for ref in content.all(Item).keys() - brewed:
        assert ref in text, f"nothing gives {ref}"
    for kind in ("craft.silver_ore", "craft.star_ore"):
        assert any(s.item == kind for s in content.all(Source).values()), kind


def test_the_valley_is_as_big_as_promised(ada: Walker) -> None:
    content = ada.simulation.world.content
    townsfolk = [n for n in content.all(Npc).values() if not n.many]
    assert len(content.all(Room)) >= 90
    assert len(townsfolk) >= 30
    assert len(content.all(Foe)) >= 20


def test_a_week_goes_by_without_anyone(ada: Walker) -> None:
    """Townsfolk keep their hours and creatures keep to their numbers with nobody there."""
    world = ada.simulation.world
    world.set_online(ada.entity, False)
    for _ in range(7 * 24):
        ada.wait(60)
    for ref, npc in world.content.all(Npc).items():
        if not npc.many:
            assert world.entities[npc_id(ref)].place, ref
    for ref, room in world.content.all(Room).items():
        for resident in room.residents:
            here = [e for e in creatures(ada, resident.npc) if e.place == f"room/{ref}"]
            assert len(here) == resident.count, (ref, resident.npc)


def test_a_song_opens_the_hall(ada: Walker) -> None:
    """Someone who never fights can get to the end of the main story too."""
    ada.wait(6)
    _verses(ada)
    ada.go("mine.winch")
    ada.go("heights.hall")
    ada.type("up")
    assert ada.place == "heights.stair"
    ada.go("heights.lantern")
    ada.talk("heights.hallin", "Not exactly", "The cold", "Come down with me", "I'll find a way")
    _finish_song(ada)
    put(ada, "heights.lantern")
    ada.talk("heights.hallin", "Come down with me", "They sing about you")
    ada.go("hold.tower")
    ada.talk("hold.wenna", "Will she")
    assert ada.ending("hold.lamp") == "the light brought home"


def _finish_song(p: Walker) -> None:
    put(p, "hold.hearth")
    p.talk("hold.lio", "Sing it as it happened")


def test_creatures_that_look_the_same_are_counted(ada: Walker) -> None:
    ada.wait(6)
    put(ada, "heights.hall")
    assert "2 frozen guests are here." in ada.type("look")


# --- What a story lover tried ------------------------------------------------------------------


@pytest.mark.parametrize(
    "words", ["put ring on shelf", "give ring to wight", "put the ring back", "return ring"]
)
def test_the_ring_can_be_given_back_in_any_words(ada: Walker, words: str) -> None:
    ada.wait(6)
    ada.talk("fen.teal", "Go on.", "I'll find the ring.", "I will.")
    ada.simulation.world.spawn("fen.ring", ada.id)
    ada.go("fen.chamber")
    ada.type(words)
    assert ada.stage("fen.ring") == "tell"


def test_a_lost_ring_goes_back_to_its_nail(ada: Walker) -> None:
    ada.wait(6)
    ada.talk("fen.teal", "Go on.", "I'll find the ring.", "I will.")
    ada.talk("hold.ott", "It came off a dead man")
    ring = next(e for e in ada.simulation.world.items(ada.id) if e.proto == "fen.ring")
    assert ada.stage("fen.ring") == "return"
    ada.simulation.world.destroy(ring)
    ada.talk("hold.ott", "I'll take it all the way")
    assert "frosted ring" in ada.type("inventory")


def test_creatures_do_not_take_presents(ada: Walker) -> None:
    ada.wait(6)
    put(ada, "fen.chamber")
    ada.simulation.world.spawn("fen.skin", ada.id)
    ada.wait(6)
    assert "no use for it" in ada.type("give skin to wight")
    assert "adder skin" in ada.type("inventory")


def test_asking_about_the_song_is_enough(ada: Walker) -> None:
    ada.wait(6)
    ada.talk("hold.lio", "What's it about?", "I'll ask them.")
    for who in ("hold.osk", "wood.sef", "fen.teal"):
        ada.find(who)
        said = ada.type(f"ask {who.partition('.')[2]} about the song")
        assert "“" in said, said
    assert ada.stage("hold.song") == "sing"
    put(ada, "heights.hall")
    assert "coats go still" in ada.type("sing")
    before = level(ada.simulation.world, ada.entity, "health")
    ada.wait(60)
    assert level(ada.simulation.world, ada.entity, "health") >= before


def test_the_nearest_word_wins(ada: Walker) -> None:
    ada.wait(6)
    ada.simulation.world.spawn("craft.healers_chain", ada.id)
    put(ada, "pass.cairn")
    assert "heap of stones" in ada.type("look cairn")
    put(ada, "wood.oak")
    assert "Lightning" in ada.type("look oak")
    put(ada, "heights.hall")
    assert "sewn in the collar" in ada.type("look coats")


def test_sneaking_twice_does_not_stand_you_up(ada: Walker) -> None:
    assert "low and quiet" in ada.type("sneak")
    assert "already" in ada.type("sneak")
    assert "straighten" in ada.type("stand up")
