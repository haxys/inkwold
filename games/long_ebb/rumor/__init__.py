"""Rumors: what people believe, how it spreads, and how it goes wrong on the way.

Each NPC keeps claims in memory, first-hand or told. When two meet, one may pass a claim
on. A retelling can lose the place, grow worse, or land on somebody the teller dislikes.
Believing a claim moves regard for its subject, and regard sets prices, votes and talk.
"""

from __future__ import annotations

from engine.api import ContentType, Game, Hour, Met
from games.long_ebb.rumor import asking
from games.long_ebb.rumor.asking import answer, news, rumors, tell_
from games.long_ebb.rumor.beliefs import Believes, Convince, Heard, Rumor, Sown, fade, sow
from games.long_ebb.rumor.proving import Shown, show
from games.long_ebb.rumor.spreading import Gossiped, gossip, narrate, overhear


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "rumor",
            Rumor,
            "rumors.yaml",
            "Something an NPC believes from the start.",
            "holder: lowtown.grete\nact: common.took\nabout: lowtown.pip\n",
        )
    )
    game.add_component("sown", Sown)
    game.add_event(Gossiped, narrate)
    game.add_event(Shown)
    game.on(Met, gossip)
    game.on(Hour, fade)
    game.on(Gossiped, overhear)
    game.on_content(sow)
    game.add_answerer(answer)
    for slot in asking.SLOTS:
        game.add_slot(slot)
    for item in (rumors, news, tell_, show):
        game.add_command(item)
    game.add_condition("believes", Believes)
    game.add_condition("heard", Heard)
    game.add_effect("convince", Convince)
    game.add_mechanic("rumors", "Claims spread between people and change on the way.")
