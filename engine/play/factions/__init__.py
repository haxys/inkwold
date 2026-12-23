"""Factions: people with a purpose, whom players can please, cross and join.

Called by ``Game.allow_factions``. A faction is content. What someone has done for each, and which
one they belong to, is theirs.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from engine.play.factions.contest import (
    CONTEST,
    Contests,
    ContestTurned,
    Holds,
    contests,
    fade,
    holder,
    lend,
    narrate,
    section,
)
from engine.play.factions.definition import FACTION, Faction, Rank
from engine.play.factions.rules import (
    ChangeStanding,
    HasStanding,
    IsMember,
    JoinFaction,
    LeaveFaction,
)
from engine.play.factions.standing import (
    Allegiance,
    StandingChanged,
    faction_of,
    factions,
    leave,
    please,
    rank_in,
    rank_of,
    standing_of,
)
from engine.play.panels import Row
from engine.play.parsing.commands import Refused, Turn, command
from engine.play.sheets import Section, show_sheet
from engine.play.view import View
from engine.text import Line, article, capital, text
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

WORDS = {
    "better": "Your standing with {name} is {standing} now.",
    "worse": "Your standing with {name} is down to {standing}.",
    "joined": "You belong to {name} now. You are {rank}.",
    "risen": "You have risen in {name}. You are {rank} now.",
    "fallen": "You have come down in {name}. You are {rank} now.",
    "left": "You no longer belong to {name}.",
}


def _narrate(event: StandingChanged, view: View) -> Line:
    rank = article(event.rank) if event.rank else ""
    words = WORDS[event.how].format(name=event.name, standing=event.standing, rank=rank)
    return view.line(event, words, "quiet" if event.how in ("better", "worse") else "notice")


@command(
    "factions",
    help="See who wants what, what they think of you, and where you belong.",
    verbs=["faction", "standing", "reputation", "my faction"],
    group="You",
    details="You can belong to one at a time. What you do for one may cost you with another.",
)
def show_factions(turn: Turn) -> None:
    world, player = turn.world, turn.player
    sections = [
        Section(capital(each.name), tuple(_rows(world, player, each)), each.summary)
        for each in factions(world).values()
    ]
    sections += [section(world, contest) for contest in contests(world)]
    show_sheet(world, player, "Factions", sections, "factions")


def _rows(world: World, who: Entity, faction: Faction) -> Iterator[Row]:
    standing, mine = standing_of(who, faction.id), faction_of(world, who) is faction
    if not mine:
        yield Row("Standing", (text(f"{standing}."),))
        if faction.lead and faction_of(world, who) is None:
            yield Row("", (text(faction.lead),))
        return
    index = rank_in(faction, standing)
    rank = faction.ranks[index - 1]
    yield Row("You are", (text(f"{article(rank.name)}. {rank.says}".strip()),))
    if index < len(faction.ranks):
        ahead = faction.ranks[index]
        words = f"{standing}. At {ahead.at} you will be {article(ahead.name)}. {ahead.says}"
        share = (standing - rank.at) / (ahead.at - rank.at)
        yield Row("Standing", (text(words.strip()),), max(0.0, share))
    else:
        yield Row("Standing", (text(f"{standing}. There is no higher to go."),))


@command(
    "faction leave",
    "",
    "{sure:words}",
    help="Leave the faction you belong to. They will think half as much of you.",
    verbs=["leave faction"],
    group="You",
)
def leave_faction(turn: Turn) -> None:
    faction = faction_of(turn.world, turn.player)
    if faction is None:
        raise Refused("You don't belong to any.")
    if not turn.has("sure") or turn.text("sure").strip(" .!").casefold() != "for good":
        raise Refused(
            f"You would lose your rank, and half of what {faction.name} think of you. To go ahead, "
            "type “faction leave for good”."
        )
    leave(turn.world, turn.player)


def _lend(world: World, who: Entity, number: str) -> float:
    rank = rank_of(world, who) if who.has(Allegiance) else None
    if rank is None:
        return 0.0
    return rank.lends.get(number, 0.0) + lend(world, who.need(Allegiance).member, number)


def _belonging(world: World, viewer: Entity, target: Entity) -> str:
    """What someone is in their faction, for whoever looks at them."""
    faction, rank = faction_of(world, target), rank_of(world, target)
    return f"They are {article(rank.name)} of {faction.name}." if faction and rank else ""


def install(game: Game) -> None:
    game.add_content_type(FACTION)
    game.add_component("allegiance", Allegiance)
    game.add_event(StandingChanged, _narrate)
    game.add_command(show_factions)
    game.add_command(leave_faction)
    game.add_condition("standing", HasStanding)
    game.add_condition("member", IsMember)
    game.add_effect("standing", ChangeStanding)
    game.add_effect("join_faction", JoinFaction)
    game.add_effect("leave_faction", LeaveFaction)
    game.add_lender(_lend)
    game.add_describer(_belonging)
    game.add_content_type(CONTEST)
    game.add_component("contests", Contests)
    game.add_event(ContestTurned, narrate)
    game.add_condition("holds", Holds)
    game.add_system("contests", fade, every=30)
    game.add_mechanic("contests", "What players do for rival factions decides who has what.")
    game.add_mechanic("factions", "Factions remember what is done for them, and can be joined.")


__all__ = [
    "Allegiance",
    "Faction",
    "Rank",
    "StandingChanged",
    "faction_of",
    "holder",
    "please",
    "rank_of",
    "standing_of",
]
