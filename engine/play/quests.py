"""Quests: per-player stories that move when their conditions come true."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.contentset import ContentSet
from engine.content.definitions import Quest
from engine.content.rules import passes, run
from engine.play.groups.roll import companions
from engine.world.components import Journal, QuestState
from engine.world.entity import Entity
from engine.world.events import Event, QuestChanged
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


MAX_STEPS = 20
"""How many stages one quest may pass through at once, so that a circle of them ends."""


def begin(world: World, player: Entity, ref: str) -> None:
    quest = world.content.find(Quest, ref)
    journal = player.need(Journal)
    if quest and ref not in journal.quests:
        _enter(world, player, ref, quest, next(iter(quest.stages)))


def advance(world: World, player: Entity, ref: str, stage: str) -> None:
    quest = world.content.find(Quest, ref)
    state = player.need(Journal).quests.get(ref)
    if quest and state and not state.ending and stage in quest.stages and state.stage != stage:
        _enter(world, player, ref, quest, stage)


def _enter(world: World, player: Entity, ref: str, quest: Quest, stage: str) -> None:
    """Bring someone to a stage, and with them any companions who were just as far, if it is shared.

    What it took to get there is asked of one of them. What the stage gives, each of them gets.
    """
    left, reached = _stage_of(player, ref), [player]
    if quest.stages[stage].shared:
        reached += [who for who in companions(world, player) if _stage_of(who, ref) == left]
    for who in reached:
        if _stage_of(who, ref) == left:  # What another was given may have moved them on already.
            _reach(world, who, ref, quest, stage)


def _stage_of(player: Entity, ref: str) -> str:
    """Where someone is in a quest, or nothing if they have yet to begin it."""
    state = player.need(Journal).quests.get(ref)
    return state.stage if state else ""


def _reach(world: World, player: Entity, ref: str, quest: Quest, stage: str) -> None:
    definition = quest.stages[stage]
    player.need(Journal).quests[ref] = QuestState(stage, world.tick, definition.ending)
    world.emit(
        QuestChanged(
            actor=player.id, to=(player.id,), quest=ref, stage=stage, ending=definition.ending
        )
    )
    run(definition.do, world.context(player))


def check(world: World, player: Entity) -> None:
    """Advance every quest whose conditions now hold, and begin any that start themselves."""
    openings: list[str] = world.content.cached("self_starting", _self_starting)
    begun = player.need(Journal).quests
    for ref in openings:
        if ref not in begun:
            opening = world.content.need(Quest, ref).begin
            if passes(opening, world.context(player)):
                begin(world, player, ref)
    for ref in list(begun):
        for _ in range(MAX_STEPS):
            if not _move_on(world, player, ref):
                break


def _move_on(world: World, player: Entity, ref: str) -> bool:
    """Take a quest to its next stage, if it is time. Returns whether it was."""
    quest, state = world.content.find(Quest, ref), player.need(Journal).quests[ref]
    if quest is None or state.ending or state.stage not in quest.stages:
        return False
    context, ways = world.context(player), quest.stages[state.stage].advance
    step = next((way for way in ways if passes(way.when, context)), None)
    if step is None:
        return False
    run(step.do, context)
    _enter(world, player, ref, quest, step.to)
    return True


def _self_starting(content: ContentSet) -> list[str]:
    return [ref for ref, quest in content.all(Quest).items() if quest.begin]


def _after_event(world: World, event: Event) -> None:
    actor = world.get(event.actor)
    if actor and actor.kind == "player" and not isinstance(event, QuestChanged):
        check(world, actor)


def _each_tick(world: World) -> None:
    for player in world.players():
        check(world, player)


def install(game: Game) -> None:
    game.on(Event, _after_event)
    game.add_system("quests", _each_tick, every=5)
