"""Shops with only so much silver, and shelves where people's own work stands."""

from __future__ import annotations

from engine.api import ContentType, Entity, Game, Hour, Panel, Row, World, link
from games.cairnhold.trade.browsing import WARE, wares
from games.cairnhold.trade.consigning import leave
from games.cairnhold.trade.counter import buy, sell
from games.cairnhold.trade.definitions import Market, OnSale, Priced, Shop, Traded
from games.cairnhold.trade.prices import takes
from games.cairnhold.trade.stalls import stall_here
from games.cairnhold.trade.stands import is_row
from games.cairnhold.trade.telling import narrate
from games.cairnhold.trade.town import hourly, open_new


def _rows(world: World, player: Entity) -> list[Row]:
    if is_row(world, world.where(player)):
        return [Row("Stalls", (link("Buy or sell", "wares"),))]
    stall = stall_here(world, player)
    return [Row(stall.shop.name, (link("Buy or sell", "wares"),))] if stall else []


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    stall = stall_here(world, viewer) if thing.kind == "npc" else None
    mine = stall is not None and stall.keeper is thing
    return "They are buying and selling. “Wares” shows what." if mine else ""


def _offers(world: World, viewer: Entity, thing: Entity) -> list[str]:
    if thing.kind != "item" or thing.place != viewer.id or world.is_worn(thing):
        return []
    stall = stall_here(world, viewer)
    return ["sell"] if stall and takes(stall, viewer, thing) else []


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "shop",
            Shop,
            "shops.yaml",
            "Someone who buys and sells.",
            "name: The corner table\nkeeper: {npc}\nsells: {{item}: 2}\nbuys: [material]\n",
        )
    )
    game.add_component("market", Market)
    game.add_component("on_sale", OnSale)
    game.add_component("priced", Priced)
    game.add_event(Traded, narrate)
    game.add_slot(WARE)
    for each in (wares, buy, sell, leave):
        game.add_command(each)
    game.on(Hour, hourly)
    game.on_content(open_new)
    game.add_panel(Panel("trade", "Trade", _rows, order=9, pinned=True))
    game.add_describer(_look)
    game.add_offers(_offers)
    game.add_mechanic("trade", "Shops buy and sell, for what a thing is worth and how you ask.")
    game.add_mechanic("consigning", "Shops sell what you leave with them, at your price.")
    game.add_mechanic("stalls", "Players can keep a stall, which sells while they are away.")
