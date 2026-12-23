"""Brewing: finding out what plants do, and mixing those that agree."""

from __future__ import annotations

from engine.api import ContentType, Entity, Game, World, listing
from games.cairnhold.brewing.bottles import POTION, Brewed, coat, drink
from games.cairnhold.brewing.definitions import Ingredient, Tasted, Trait, found_in, ingredient
from games.cairnhold.brewing.rules import Restore
from games.cairnhold.brewing.still import brew
from games.cairnhold.brewing.tasting import plants, taste
from games.cairnhold.making import at_station


def _offers(world: World, viewer: Entity, thing: Entity) -> list[str]:
    if thing.place != viewer.id or thing.kind != "item":
        return []
    if thing.has(Brewed):
        return ["drink"] if thing.proto == POTION else []
    found = ingredient(world, thing)
    if found is None:
        return []
    learned = found_in(viewer, found)
    return ["taste"] if len(learned) < len(found.traits) else []


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    found = ingredient(world, thing) if thing.kind == "item" else None
    if found is None:
        return ""
    learned = found_in(viewer, found)
    if not learned:
        where = " There is a still here." if at_station(world, viewer, "still") else ""
        return f"It might do something. You would have to taste it.{where}"
    return f"It has {listing([world.content.need(Trait, t).name for t in learned])} in it."


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "trait",
            Trait,
            "traits.yaml",
            "Something a plant does.",
            "name: rest\nsummary: 'It gives back {n} Stamina.'\nrestores: {stamina: 20}\n",
            shared=True,
        )
    )
    game.add_content_type(
        ContentType(
            "ingredient",
            Ingredient,
            "ingredients.yaml",
            "Something that can go into a still.",
            "item: {item}\ntraits: [{trait}]\n",
        )
    )
    game.add_component("tasted", Tasted)
    game.add_component("brewed", Brewed)
    for each in (taste, brew, drink, coat, plants):
        game.add_command(each)
    game.add_offers(_offers)
    game.add_describer(_look)
    game.add_effect("restore", Restore)
    game.add_mechanic("brewing", "Plants that have something in common can be brewed for it.")
