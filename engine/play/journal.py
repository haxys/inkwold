"""Commands for remembering what you are in the middle of."""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from engine.content.definitions import Quest, Stage
from engine.play.errands.work import entries
from engine.play.parsing.commands import Turn, command
from engine.play.prose import tell_of
from engine.play.routes import next_way
from engine.text import Line, Span, link, strong, text
from engine.world.components import Journal, QuestState
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

LEADS = 2
"""How many places to start are offered at once."""
ANYTHING = {"now", "next", "here", "now?"}
"""What can follow “hint” without naming a quest."""


def _quests(world: World, player: Entity) -> Iterator[tuple[Quest, QuestState, Stage | None]]:
    """Every quest someone has begun, how it stands, and the stage it is at."""
    for ref, state in player.need(Journal).quests.items():
        if quest := world.content.find(Quest, ref):
            yield quest, state, quest.stages.get(state.stage)


@command(
    "journal",
    help="See what you are in the middle of.",
    verbs=["quests", "quest", "log", "j"],
    group="Knowing",
)
def journal(turn: Turn) -> None:
    world, player = turn.world, turn.player
    known, jobs = list(_quests(world, player)), entries(world, player)
    if not known and not jobs:
        turn.tell("Your journal is empty. Talk to people; most of them want something.")
        return
    for quest, state, stage in known:
        if not state.ending:
            told = tell_of(world, player, stage.journal) if stage else ""
            words = text(f" — {told or 'You have lost the thread of this.'}")
            more = [text(" "), link("hint", f"hint {quest.name}")] if stage and stage.hint else []
            world.show(player, Line("journal", [strong(quest.name), words, *more]))
    for job in jobs:
        words = text(f" — {job.words} ")
        world.show(
            player, Line("journal", [strong(job.name), words, link("hint", f"hint {job.name}")])
        )
    for quest, state, _ in known:
        if state.ending:
            ended = text(f" — ended: {state.ending}.")
            world.show(player, Line("journal", [strong(quest.name), ended], "quiet"))


@command(
    "hint",
    "",
    "{words:words}",
    help="Get a nudge on a quest you are in the middle of.",
    verbs=["hint for", "i'm stuck", "stuck", "what now", "what next", "what should i do",
           "what do i do", "what can i do", "what am i doing", "hints"],
    group="Knowing",
    details="With nothing on the go, it says where something might be starting.",
)  # fmt: skip
def hint(turn: Turn) -> None:
    wanted = turn.text("words").lower().strip(" ?.!") if turn.has("words") else ""
    hints = list(_hints(turn.world, turn.player, "" if wanted in ANYTHING else wanted))
    hints = hints or _leads(turn.world, turn.player)
    for spans in hints:
        turn.show(Line("hint", spans))
    if not hints:
        turn.tell("Nothing is waiting on you. Go where you like, and ask people about things.")


def _hints(world: World, player: Entity, wanted: str) -> Iterator[list[Span]]:
    """What to do next in each quest and job under way whose name fits."""
    for quest, state, stage in _quests(world, player):
        if not state.ending and wanted in quest.name.lower():
            words = tell_of(world, player, stage.hint or stage.journal) if stage else ""
            way = _way_to(world, player, stage.at) if stage and stage.at else []
            yield [strong(f"{quest.name}: "), text(words), *way]
    for job in entries(world, player):
        if wanted in job.name.lower():
            way = _way_to(world, player, job.at) if job.at else []
            yield [strong(f"{job.name}: "), text(job.words), *way]


def _leads(world: World, player: Entity) -> list[list[Span]]:
    """Where something might be starting, and what is left to do after what has ended."""
    begun = player.need(Journal).quests
    quests = world.content.all(Quest).items()
    leads = [quest.lead for ref, quest in quests if quest.lead and ref not in begun]
    after = [
        words
        for _, state, stage in _quests(world, player)
        if state.ending and stage and (words := tell_of(world, player, stage.hint))
    ]
    return [[text(words)] for words in [*leads[:LEADS], *after[-LEADS:]]]


def _way_to(world: World, player: Entity, ref: str) -> list[Span]:
    """Which way somewhere is, for a hint about it."""
    goal = world.room(ref)
    way = next_way(world, player.place or "", goal.id, player) if goal else None
    if goal is None or way is None:
        return []
    name = world.name(goal)
    return [text(f" For {name}, start by going "), link(way, f"go {way}"), text(".")]


def install(game: Game) -> None:
    game.add_command(journal)
    game.add_command(hint)
