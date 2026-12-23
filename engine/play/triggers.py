"""Running the triggers and actions builders attach to rooms, items and NPCs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.content.definitions import Action, Item, Npc, Room, Trigger
from engine.content.rules import RuleContext, passes, run
from engine.world.components import Journal
from engine.world.entity import Entity
from engine.world.events import Event, Used
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


def react(world: World, event: Event) -> None:
    """Fire triggers on the room where an event happened, those in it, and its subjects."""
    actor = world.get(event.actor)
    for owner in _concerned(world, event, actor):
        definition = world.definition(owner)
        if isinstance(definition, Room | Item | Npc):
            for index, trigger in enumerate(definition.triggers):
                if trigger.on == event.kind:
                    _fire(world.context(actor, owner, event), trigger, index)


def _concerned(world: World, event: Event, actor: Entity | None) -> list[Entity]:
    """Everything whose triggers an event might set off, in order."""
    subjects = [found for id in event.subjects() if (found := world.get(id))]
    beside = subjects if actor is None else [*subjects, actor]
    place = world.get(event.place) or next(filter(None, map(world.where, beside)), None)
    owners = {subject.id: subject for subject in subjects}
    if place:
        owners[place.id] = place
        for npc in world.characters(place.id):
            if npc.kind == "npc" and npc is not actor:
                owners[npc.id] = npc
    return list(owners.values())


def _fire(context: RuleContext, trigger: Trigger, index: int) -> None:
    """Run one trigger if its conditions hold and, when it is to run once, it hasn't yet."""
    actor, owner = context.actor, context.this
    if not passes(trigger.when, context):
        return
    if trigger.once:
        if actor is None or owner is None or actor.kind != "player":
            return
        fired, mark = actor.need(Journal).fired, f"{owner.kind}/{owner.proto}#{index}"
        if mark in fired:
            return
        fired[mark] = context.world.tick
    run(trigger.do, context)


def perform(world: World, actor: Entity, owner: Entity, verb: str, action: Action) -> None:
    """Carry out an authored action."""
    context = world.context(actor, owner)
    works = passes(action.when, context)
    effects = action.do if works else action.otherwise
    if not works and not effects:
        world.tell(actor, "Nothing happens.")
        return
    run(effects, context)
    if works:
        place = world.where_id(actor)
        world.emit(Used(actor=actor.id, target=owner.id, verb=verb, place=place))


def install(game: Game) -> None:
    game.on(Event, react)
