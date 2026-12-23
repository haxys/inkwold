"""Fighting: each move takes seconds, and the other side shows what is coming.

Nobody wins by typing fast. A blow is seen before it lands, and the question is what to do about
it: block it, dodge it, or shove them off it. Each answer costs something.
"""

from __future__ import annotations

from engine.api import Game, Panel
from games.cairnhold.fight.bouts import Raised, answers, narrate
from games.cairnhold.fight.commands import (
    attack,
    block,
    dodge,
    feint,
    heavy,
    more_time,
    shove,
    usual_time,
)
from games.cairnhold.fight.events import (
    Shoved,
    Squared,
    Struck,
    narrate_blow,
    narrate_shove,
    narrate_stance,
)
from games.cairnhold.fight.rules import HasBested, felled
from games.cairnhold.fight.sides import offers, rows
from games.cairnhold.fight.swinging import broken, land_shove, lower, swing
from games.cairnhold.vitals.fights import Fell


def install(game: Game) -> None:
    for event, narrator in (
        (Struck, narrate_blow),
        (Squared, narrate_stance),
        (Shoved, narrate_shove),
        (Raised, narrate),
    ):
        game.add_event(event, narrator)
    for each in (attack, block, dodge, shove, heavy, feint, more_time, usual_time):
        game.add_command(each)
    game.add_task("swing", swing, broken)
    game.add_task("ready", lower, broken)
    game.add_task("shove", land_shove, broken)
    game.add_offers(offers)
    game.add_urgent(answers)
    game.add_condition("bested", HasBested)
    game.add_goal("felled", "Bring down {what}.", "npc", Fell, felled)
    game.add_panel(Panel("fight", "The fight", rows, order=1, pinned=True))
    game.add_mechanic("fighting", "Blows are seen coming, and each has an answer.")
    game.add_mechanic("arena", "People may fight each other only in the ring.")
    game.add_mechanic("bouts", "People in the ring show their blows, and can lie about them.")
