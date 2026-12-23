"""The stories beyond the valley, and those of the four factions, played to every ending."""

from __future__ import annotations

from engine.api import Allegiance, standing_of
from tests.cairn import put
from tests.cairn_tales import creatures, fell, skilled, story
from tests.past_tales import STORIES
from tests.walker import Walker

__all__ = ["STORIES"]

# --- Lorn Mere, the Under-Road and the High Moor ----------------------------------------------


def _climb_belfry(p: Walker) -> None:
    p.wait(6)
    p.talk("mere.una", "You look tired", "I'll go up")
    p.go("mere.belfry")
    assert "won't let go" in p.type("ring bell")
    fell(p, "mere.bellman")


@story("mere.bell", "rung at last")
def _rung(p: Walker) -> None:
    _climb_belfry(p)
    assert "eleven doors" in p.type("ring bell")
    p.talk("mere.una", "Every door")
    assert "ferry token" in p.type("inventory")


@story("mere.bell", "let lie")
def _silent(p: Walker) -> None:
    _climb_belfry(p)
    p.type("take clapper")
    p.talk("mere.una", "I took the clapper")


def _to_digger(p: Walker) -> None:
    p.wait(6)
    p.talk("deep.moss", "What is that knocking", "I'll go and stop it")
    p.go("deep.works")
    assert "noticed that you aren't rock" in p.type("east")


@story("deep.knocking", "the knocking stopped")
def _stopped(p: Walker) -> None:
    _to_digger(p)
    fell(p, "deep.digger")
    p.type("take hammer")
    p.talk("deep.moss", "I had to break it")


@story("deep.knocking", "a new order")
def _ordered(p: Walker) -> None:
    _to_digger(p)
    assert "where to put your hand" in p.type("give order")
    skilled(p, smithing=22)
    assert "that's enough, thank you" in p.type("give order")
    p.talk("deep.moss", "I told it")
    assert "Digger's hammer" in p.type("inventory")


def _wool(p: Walker) -> None:
    p.wait(6)
    put(p, "moor.edge")
    p.talk("moor.ysolt", "We thought", "What happened", "I could make them stop")
    assert p.stage("moor.wool") == "choose"


@story("moor.wool", "bread for wool")
def _bread(p: Walker) -> None:
    _wool(p)
    put(p, "hold.square")
    p.talk("hold.corvin", "There are people on the moor", "Hungry people")


@story("moor.wool", "driven off")
def _driven(p: Walker) -> None:
    _wool(p)
    put(p, "moor.far")
    fell(p, "moor.captain")
    p.talk("moor.ysolt", "Your captain is dead")


# --- The Watch --------------------------------------------------------------------------------


@story("watch.irons", "all's well")
def _irons(p: Walker) -> None:
    p.wait(6)
    p.talk("watch.stroud", "What would you want", "I'll walk it")
    for room in ("pass.lookout", "wood.edge", "fen.causeway"):
        p.go(room)
        assert "strike it once" in p.type("strike iron")
    p.talk("watch.stroud", "All's well", "Put me down")
    assert "a Recruit of the Watch" in p.type("look at me") or "Recruit" in p.type("factions")


def _north_tower(p: Walker) -> None:
    _irons(p)
    p.talk("watch.stroud", "Who is that", "I'll find him")
    p.go("hold.records")
    p.type("find order")
    assert p.stage("watch.relief") == "tower"
    put(p, "moor.fort")
    p.go("moor.tower")


@story("watch.relief", "relieved")
def _relieved(p: Walker) -> None:
    _north_tower(p)
    assert "Nothing to report" in p.type("read order")
    put(p, "hold.wall")
    p.talk("watch.stroud", "He was still at his post. I read")


@story("watch.relief", "fell at his post")
def _felled(p: Walker) -> None:
    _north_tower(p)
    fell(p, "moor.watchman")
    p.type("take horn")
    put(p, "hold.wall")
    p.talk("watch.stroud", "He was still at his post. He wouldn't")


# --- The Lamplighters -------------------------------------------------------------------------


@story("lamps.wayside", "three white pins")
def _wayside(p: Walker) -> None:
    p.wait(6)
    p.talk("lamps.perrin", "Why is it sad", "I'll light them")
    for room in ("pass.switchbacks", "wood.path", "fen.barrow"):
        p.go(room)
        p.until("somebody being late", "light lamp")
    p.talk("lamps.perrin", "You do one", "Yes, please")


def _beacons(p: Walker) -> None:
    _wayside(p)
    p.talk("lamps.perrin", "What are the pins", "I'll light them again")
    for room, foe in (("low", ""), ("high", "moor.drift"), ("far", "moor.captain")):
        put(p, "hold.hearth")
        p.wait(120)
        put(p, f"moor.{room}")
        while foe and any(e.place == p.entity.place for e in creatures(p, foe)):
            fell(p, foe)
        p.type("light beacon")
    assert p.stage("lamps.beacons") == "turn"
    put(p, "hold.tower")


@story("lamps.beacons", "a light for strangers")
def _strangers(p: Walker) -> None:
    _beacons(p)
    p.talk("lamps.perrin", "What would you do", "North")


@story("lamps.beacons", "a light for home")
def _for_home(p: Walker) -> None:
    _beacons(p)
    p.talk("lamps.perrin", "South")


# --- The Owls ---------------------------------------------------------------------------------


@story("owls.borrowed", "nobody missed them")
def _borrowed(p: Walker) -> None:
    p.wait(6)
    p.talk("owls.wren", "What do you want to be found", "I'll get them")
    put(p, "hold.gatehouse")
    assert "Can I help you" in p.type("take key")
    p.type("sneak")
    for room, thing in (("gatehouse", "key"), ("smithy", "spectacles"), ("records", "pencil")):
        p.go(f"hold.{room}")
        p.type(f"take {thing}")
    assert p.stage("owls.borrowed") == "show"
    p.type("stand up")
    p.talk("owls.wren", "It was blunt", "I'm in")


def _tin_case(p: Walker) -> None:
    _borrowed(p)
    p.talk("owls.wren", "You look as if", "I'll fetch it")
    p.go("mere.cellar")
    assert "The water between you" in p.type("take case")
    fell(p, "mere.pike")
    p.type("take case")
    assert p.stage("owls.case") == "decide"


@story("owls.case", "sold south")
def _sold(p: Walker) -> None:
    _tin_case(p)
    p.talk("owls.wren", "I have your tin case", "Here. Sell it")


@story("owls.case", "left on a step")
def _given(p: Walker) -> None:
    _tin_case(p)
    p.talk("hold.tamsin", "Somebody left")
    assert "waited thirty years" in p.talk("owls.wren", "I gave your case")


# --- The Delvers ------------------------------------------------------------------------------


@story("delve.props", "they held")
def _props(p: Walker) -> None:
    p.wait(6)
    p.talk("delve.gudrun", "What should I want", "I'll do it")
    p.go("mine.gallery")
    assert "two ash poles" in p.type("set props")
    for _ in range(6):
        p.simulation.world.spawn("craft.ash_pole", p.id)
    for room in ("gallery", "flooded", "glow"):
        p.go(f"mine.{room}")
        p.type("set props")
    p.talk("delve.gudrun", "They're good", "I'd like that")
    assert "ash pole" not in p.type("inventory")


def _board(p: Walker) -> None:
    _props(p)
    p.talk("delve.gudrun", "Why did the mine shut", "I'll go and look")
    p.go("deep.tally")
    p.type("take board")
    assert p.stage("delve.tally") == "say"


@story("delve.tally", "the names read out")
def _read(p: Walker) -> None:
    _board(p)
    p.talk("delve.gudrun", "Read it")


@story("delve.tally", "a broken board")
def _hidden(p: Walker) -> None:
    _board(p)
    p.talk("delve.gudrun", "(Rub out")


# --- What the fire sits on --------------------------------------------------------------------


def _seat(p: Walker, faction: str = "") -> None:
    if faction:
        p.entity.put(Allegiance({faction: 160}, faction))
    _ordered(p)
    p.talk("deep.moss", "Where does the warm")
    p.go("deep.seat")
    assert p.stage("deep.seat") == "choose"


def _as(faction: str, words: str) -> None:
    def play(p: Walker) -> None:
        _seat(p, faction)
        p.type(words)
        assert standing_of(p.entity, faction) == 280

    story("deep.seat", SEATS[faction])(play)


SEATS = {
    "watch.watch": "a door with a guard on it",
    "lamps.lamps": "carried on",
    "delve.delvers": "a careful working",
    "owls.owls": "a thing worth knowing",
}
_as("watch.watch", "set guard")
_as("lamps.lamps", "carry flame")
_as("delve.delvers", "mark working")
_as("owls.owls", "say nothing")


@story("deep.seat", "left sleeping")
def _left(p: Walker) -> None:
    _seat(p)
    for words in ("set guard", "carry flame", "mark working", "learn the way"):
        p.type(words)
        assert p.stage("deep.seat") == "choose", "that is for somebody else to do"
    p.type("cover it")
