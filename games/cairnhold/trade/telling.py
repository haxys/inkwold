"""What people see of a trade."""

from __future__ import annotations

from engine.api import Entity, Line, View, World, article
from games.cairnhold.skills.growing import practise
from games.cairnhold.trade.definitions import TRADE, Traded
from games.cairnhold.trade.stalls import Stall


def traded(stall: Stall, who: Entity, how: str, name: str, proto: str, silver: int) -> None:
    """Let everyone see a trade, and whoever made it learn from it."""
    if how != "left":
        practise(stall.world, who, TRADE, 1 + min(20, silver / 10))
    say_traded(stall.world, who, how, name, proto, silver, stall.shop.id)


def say_traded(
    world: World, who: Entity, how: str, name: str, proto: str, silver: int, shop: str = ""
) -> None:
    """Let everyone see something change hands."""
    world.emit(
        Traded(
            actor=who.id,
            place=who.place,
            how=how,
            name=name if name[0].isdigit() else article(name),
            proto=proto,
            silver=silver,
            shop=shop,
        )
    )


def narrate(event: Traded, view: View) -> Line:
    forms = {
        "bought": f"{{actor buy}} {event.name} for {event.silver} silver.",
        "sold": f"{{actor sell}} {event.name} for {event.silver} silver.",
        "left": f"{{actor leave}} {event.name} to be sold for {event.silver} silver.",
    }
    return view.line(event, forms[event.how], "action")
