"""Property: rooms, chests and stalls that a player can have for their own."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.play.property import commands
from engine.play.property.deeds import (
    PROPERTY,
    Deed,
    Deeds,
    Property,
    deeds,
    is_let_in,
    properties,
    property_of,
)
from engine.play.property.keeping import (
    PropertyChanged,
    collect_rent,
    keep_hands_off,
    keep_out,
    keep_within,
    narrate,
    pass_on,
)
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def _whose(world: World, viewer: Entity, target: Entity) -> str:
    """Whose a chest or a room is, for whoever looks at it."""
    found = property_of(world, target)
    deed = deeds(world).get(found[0]) if found else None
    if found is None or (deed and target.kind == "room"):
        return ""
    if deed is None:
        return "It could be yours. “Home” shows how."
    return "It is yours." if deed.owner == viewer.id else f"It is {world.name(deed.owner)}'s."


def install(game: Game) -> None:
    if not game.vocabulary.commands.get("mail"):
        raise ValueError("call allow_mail before allow_property, which sends people their things")
    game.add_content_type(PROPERTY)
    game.add_component("deeds", Deeds)
    game.add_event(PropertyChanged, narrate)
    game.add_slot(commands.PROPERTY_SLOT)
    game.add_slot(commands.YOURS)
    for each in (
        commands.home,
        commands.take,
        commands.pay,
        commands.invite,
        commands.remove,
        commands.share,
        commands.give_up,
    ):
        game.add_command(each)
    game.add_guard("move", keep_out)
    game.add_guard("take", keep_hands_off)
    game.add_guard("drop", keep_within)
    game.on_farewell(pass_on)
    game.add_describer(_whose)
    game.add_system("rent", collect_rent, every=30)
    game.add_mechanic("property", "Rooms, chests and stalls can be a player's own.")


__all__ = [
    "Deed",
    "Deeds",
    "Property",
    "PropertyChanged",
    "deeds",
    "is_let_in",
    "properties",
    "property_of",
]
