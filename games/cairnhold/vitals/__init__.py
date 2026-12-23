"""Health, Stamina and Ember: what a body has to spend, and what becomes of it at nothing."""

from __future__ import annotations

from engine.api import ContentType, Game, Panel
from games.cairnhold.vitals.creatures import Blow, Foe
from games.cairnhold.vitals.falling import narrate
from games.cairnhold.vitals.fights import Bested, Fell, Fight, Hurt
from games.cairnhold.vitals.gauges import GAUGES, rest, rows


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "blow",
            Blow,
            "blows.yaml",
            "One way a creature attacks.",
            "name: bite\ntell: shows its teeth\nhit: bite\nforce: 10\n",
            shared=True,
        )
    )
    game.add_content_type(
        ContentType(
            "foe",
            Foe,
            "foes.yaml",
            "What makes a kind of creature dangerous.",
            "npc: {npc}\nhealth: 40\nblows: [{blow}]\n",
        )
    )
    game.add_component("fight", Fight)
    game.add_component("hurt", Hurt)
    game.add_component("bested", Bested)
    game.add_command(rest)
    game.also_say("back", "flee", "retreat", "run away", "run for it", "escape")
    game.also_say("remove", "sheathe", "sheath", "lower")
    game.also_say("wear", "draw", "unsheathe", "ready")
    game.add_event(Fell, narrate)
    for gauge in GAUGES:
        game.add_gauge(gauge)
    game.add_panel(Panel("you", "You", rows, order=2, pinned=True))
    game.add_mechanic("vitals", "Health, Stamina and Ember are spent, and come back with rest.")
