"""Trade: goods are made from other goods, carried by people, and run out.

Shops hold counts of wares. Recipes turn one shop's wares into others while their worker is at
work. Hauls move them between shops in someone's arms, along the same roads and through the same
tides as everyone else. Prices follow what is left, so a flooded causeway is dear bread.
"""

from __future__ import annotations

from engine.api import Game, Hour
from games.long_ebb.trade import definitions
from games.long_ebb.trade.counter import (
    WARE,
    Ration,
    Traded,
    answer,
    buy,
    narrate_trade,
    sell,
    wares,
)
from games.long_ebb.trade.gathering import CROP, gather
from games.long_ebb.trade.hauling import Load, haul
from games.long_ebb.trade.hunger import starve
from games.long_ebb.trade.making import Worked, Works, narrate_work, produce, work
from games.long_ebb.trade.prices import appraise
from games.long_ebb.trade.purse import PANEL, Pay, Tallies
from games.long_ebb.trade.stock import Consume, Shelf, Stocks, Supply, fill_shelves


def install(game: Game) -> None:
    for each in definitions.TYPES:
        game.add_content_type(each)
    for part, component in {
        "shelf": Shelf,
        "works": Works,
        "load": Load,
        "ration": Ration,
    }.items():
        game.add_component(part, component)
    game.add_event(Traded, narrate_trade)
    game.add_event(Worked, narrate_work)
    game.add_slot(WARE)
    game.add_slot(CROP)
    for item in (wares, buy, sell, gather, work):
        game.add_command(item)
    game.on_content(fill_shelves)
    game.add_system("work", produce, every=5)
    game.add_system("haul", haul)
    game.on(Hour, starve)
    game.add_answerer(answer)
    game.add_describer(appraise)
    game.add_condition("tallies", Tallies)
    game.add_condition("stocks", Stocks)
    game.add_effect("pay", Pay)
    game.add_effect("consume", Consume)
    game.add_effect("supply", Supply)
    game.add_panel(PANEL)
    game.add_mechanic("trade", "Goods are made, carried, used up and priced by what is left.")
