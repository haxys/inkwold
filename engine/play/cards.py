"""People and things as cards, each with what can be done about them."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from engine.content.definitions import Item, Npc
from engine.play.carrying import bulk_of, measured
from engine.play.describing import plural_of
from engine.play.routines import doing
from engine.play.wearing import in_hand
from engine.world.components import Unique
from engine.world.entity import Entity
from engine.world.world import World

type Verbs = Mapping[str, Sequence[str]]
"""Entity id to the authored verbs on offer for it."""


def button(label: str, cmd: str) -> dict[str, str]:
    """Something to press, and the line it types."""
    return {"label": label, "cmd": cmd}


def card(world: World, player: Entity, entity: Entity, verbs: Verbs) -> dict[str, Any]:
    """An entity with the things that can be done with it."""
    shown: dict[str, Any] = {
        "id": entity.id,
        "kind": entity.kind,
        "name": world.name(entity),
        "actions": list(_actions(world, player, entity, verbs)),
    }
    person, item = world.person(entity), world.item(entity)
    if item and entity.place == player.id and world.game.settings.capacity_unit:
        shown["role"] = _how_carried(world, entity)
    if person:
        seen = "" if person.presence == "is here" else person.presence.removeprefix("is ")
        shown |= {"role": person.role, "doing": doing(world, entity) or seen}
    return shown


def piles(
    world: World, player: Entity, things: Sequence[Entity], verbs: Verbs
) -> list[dict[str, Any]]:
    """One card for each kind of thing, so that eight of something are a line and not eight."""
    kinds: dict[tuple[str, ...], list[Entity]] = {}
    for thing in things:
        alone = world.is_worn(thing) or bool(world.items(thing.id)) or thing.has(Unique)
        key = (thing.id,) if alone else (thing.proto or thing.id, world.name(thing))
        kinds.setdefault(key, []).append(thing)
    return [_pile(world, player, alike, verbs) for alike in kinds.values()]


def _pile(world: World, player: Entity, alike: Sequence[Entity], verbs: Verbs) -> dict[str, Any]:
    shown = card(world, player, alike[0], verbs)
    if len(alike) > 1:
        shown["name"] = f"{len(alike)} {plural_of(world, alike[0])}"
        if shown.get("role"):
            shown["role"] = measured(world, sum(bulk_of(world, thing) for thing in alike))
    return shown


def _how_carried(world: World, entity: Entity) -> str:
    """How something is carried, what it weighs, and how much is in it."""
    amount, inside = bulk_of(world, entity), len(world.items(entity.id))
    notes = ["in hand" if in_hand(world, entity) else "on you"] if world.is_worn(entity) else []
    notes += [measured(world, amount)] if amount else []
    notes += [f"{inside} {'thing' if inside == 1 else 'things'} inside"] if inside else []
    return ", ".join(notes)


# --- What can be done -------------------------------------------------------------------------


def _actions(
    world: World, player: Entity, entity: Entity, verbs: Verbs
) -> Iterator[dict[str, str]]:
    """The engine's own, then those in the content, then those the game adds."""
    yield button("Look", f"look #{entity.id}")
    person, item = world.person(entity), world.item(entity)
    if person:
        yield from _with_person(entity, person)
    elif item:
        yield from _with_item(world, player, entity, item)
    elif entity.kind == "player" and entity is not player:
        yield button("Whisper", f"whisper {world.name(entity)} ")
    added = [
        verb
        for offers in world.game.offers
        for verb in world.ask("offers", list[str](), offers, world, player, entity)
    ]
    for verb in (*verbs.get(entity.id, ()), *added):
        yield button(verb.capitalize(), f"{verb} #{entity.id}")


def _with_person(entity: Entity, person: Npc) -> Iterator[dict[str, str]]:
    if person.dialogue:
        yield button("Talk", f"talk to #{entity.id}")


def _with_item(
    world: World, player: Entity, entity: Entity, item: Item
) -> Iterator[dict[str, str]]:
    held = in_hand(world, entity)
    if world.is_worn(entity):
        yield button("Put away" if held else "Take off", f"remove #{entity.id}")
    elif entity.place == player.id:
        if item.wear and world.game.rules.places:
            yield button("Hold" if held else "Put on", f"wear #{entity.id}")
        yield button("Drop", f"drop #{entity.id}")
    elif not item.fixed:
        yield button("Take", f"take #{entity.id}")
    if item.text:
        yield button("Read", f"read #{entity.id}")
