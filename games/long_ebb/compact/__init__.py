"""The compact: rules people propose, vote on, and then have to live under.

A clause is authored content with a number players choose. Once passed it is enforced by the
world: it can bar a way, cap a price, or make an act a breach. A breach is not prevented.
It is a deed, so whoever sees it will talk. Townsfolk vote by their interests, by what they
believe, and by what they think of whoever proposed it, so every other system feeds a vote.
"""

from __future__ import annotations

from engine.api import ContentType, Event, Game, Moved
from games.long_ebb.compact import moot
from games.long_ebb.compact.clauses import Clause, Compact, InForce, seed
from games.long_ebb.compact.commands import CLAUSE, compact_, propose, repeal, second, vote
from games.long_ebb.compact.enforcing import bar, think_twice, watch
from games.long_ebb.compact.moot import Decided, deliberate, heed
from games.long_ebb.compact.opinion import answer


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "clause",
            Clause,
            "clauses.yaml",
            "A rule the town can vote into force.",
            "title: Quiet hours\ntext: No bells after dark.\n",
        )
    )
    game.add_component("compact", Compact)
    game.add_event(Decided)
    game.add_slot(CLAUSE)
    for item in (compact_, propose, repeal, second, vote):
        game.add_command(item)
    for action in ("move", "take", "give"):
        game.add_guard(action, bar(action))
    game.add_caution(think_twice)
    game.on(Event, watch)
    game.on(Moved, heed)
    game.on_content(seed)
    game.add_system("moot", deliberate, every=5)
    game.add_answerer(answer)
    game.add_condition("in_force", InForce)
    game.add_panel(moot.PANEL)
    game.add_mechanic("compact", "Rules are proposed, voted on, and then enforced.")
