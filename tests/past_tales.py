"""The stories that belong to who someone was, played to both of their endings."""

from __future__ import annotations

from engine.api import Entity
from engine.world.components import Journal, QuestState
from games.cairnhold.purse import pay, silver_of
from games.cairnhold.wrought import Made
from tests.cairn import put
from tests.cairn_tales import STORIES, skilled, story
from tests.walker import Walker

__all__ = ["STORIES"]


def _was(p: Walker, past: str) -> None:
    """Let the gate be quiet, and say who they were."""
    p.entity.need(Journal).quests["hold.scratches"] = QuestState("quiet", 0, "a quiet night")
    p.type(f"past {past}")


def _find_colours(p: Walker) -> None:
    _was(p, "soldier")
    p.go("pass.cairn")
    p.type("look under the stones")
    assert p.stage("pasts.colours") == "choose"


@story("pasts.colours", "hung on a wall")
def _hung(p: Walker) -> None:
    _find_colours(p)
    p.talk("watch.stroud", "They want somewhere to be")


@story("pasts.colours", "burned at the gate")
def _burned(p: Walker) -> None:
    _find_colours(p)
    p.go("hold.gatehouse")
    assert "leave it at ten" in p.type("burn the colours")


def _take_lamp(p: Walker) -> None:
    _was(p, "lamp-keeper")
    p.talk("hold.wenna", "The one that closed", "Where is it needed")
    assert p.stage("pasts.lamp") == "choose"


@story("pasts.lamp", "left for strangers")
def _outside(p: Walker) -> None:
    _take_lamp(p)
    p.go("pass.lookout")
    p.type("leave lamp")


@story("pasts.lamp", "left by a bed")
def _inside(p: Walker) -> None:
    _take_lamp(p)
    p.go("hold.quiet")
    p.type("leave the lamp")


def _wait_for_hart(p: Walker) -> None:
    _was(p, "poacher")
    p.talk("wood.rusk", "I'm looking for a white hart")
    p.go("wood.oak")
    assert "“Sneak” first" in p.type("wait for the hart")
    p.type("sneak", "wait for the hart")
    assert p.stage("pasts.hart") == "choose"


@story("pasts.hart", "let go")
def _freed(p: Walker) -> None:
    _wait_for_hart(p)
    p.type("draw the arrow")


@story("pasts.hart", "brought down")
def _killed(p: Walker) -> None:
    _wait_for_hart(p)
    p.type("finish it")


def _see_mark(p: Walker) -> None:
    _was(p, "forge hand")
    p.go("hold.gatehouse")
    assert "HALLORAN" in p.type("look for the mark")


def _own_blade(p: Walker) -> Entity:
    blade = p.simulation.world.spawn("craft.knife", p.id)
    blade.put(Made(maker=p.name, grade=1))
    return blade


@story("pasts.mark", "a mark of your own")
def _struck(p: Walker) -> None:
    _see_mark(p)
    assert "show me one" in p.talk("hold.bera", "I made them. I'd like to strike my own mark.")
    p.type("bye")
    _own_blade(p)
    p.talk("hold.bera", "I made them. I'd like to strike my own mark. This is mine")


@story("pasts.mark", "his name on it")
def _left_it(p: Walker) -> None:
    _see_mark(p)
    p.talk("hold.bera", "They're good swords")


def _show_cup(p: Walker) -> None:
    _was(p, "hedge healer")
    p.talk("hold.tamsin", "Someone drank from it")
    p.type("bye")


@story("pasts.cup", "the answer")
def _known(p: Walker) -> None:
    _show_cup(p)
    p.go("pass.meadow")
    p.simulation.world.spawn("craft.frostwort", p.id)
    p.talk("hold.tamsin", "I have it. Tell me.")


@story("pasts.cup", "poured away")
def _poured(p: Walker) -> None:
    _show_cup(p)
    p.talk("hold.tamsin", "No. I don't think that I do")


def _buy_brooch(p: Walker) -> None:
    _was(p, "peddler")
    pay(p.entity, 20)
    before = silver_of(p.entity)
    p.talk("hold.corvin", "It wasn't his mother's. I'll give you twenty")
    assert silver_of(p.entity) == before - 20


@story("pasts.brooch", "owned up")
def _owned(p: Walker) -> None:
    _buy_brooch(p)
    p.talk("hold.bera", "It's yours")


@story("pasts.brooch", "put back")
def _put_back(p: Walker) -> None:
    _buy_brooch(p)
    skilled(p, shadow=60)
    put(p, "hold.smithy")
    assert "“Sneak” first" in p.type("leave the brooch")
    p.type("sneak", "leave the brooch")
