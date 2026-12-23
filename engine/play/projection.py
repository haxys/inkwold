"""What a client shows beside the transcript: place, people, map, inventory and panels.

Projections are plain data computed from state on request. They are never stored, and the
connection layer only sends the parts that changed.
"""

from __future__ import annotations

from typing import Any

from engine.content.definitions import Quest
from engine.play.cards import Verbs, button, card, piles
from engine.play.carrying import capacity_of, load_of
from engine.play.chart import map_of
from engine.play.describing import describe_room, with_cues
from engine.play.dialogue import options, partner
from engine.play.movement import closed
from engine.play.panels import Panel
from engine.play.parsing.reader import Reader
from engine.play.prose import tell_of
from engine.text import capital
from engine.world.components import Attention, Explored, Journal
from engine.world.entity import Entity, only_looking
from engine.world.names import room_id
from engine.world.world import World


def view(world: World, player: Entity) -> dict[str, Any]:
    """Everything standing on screen, by section. Drawing it leaves the world as it was."""
    with only_looking():
        return _surroundings(world, player) | _meters(world, player)


def meters(world: World, player: Entity) -> dict[str, Any]:
    """The parts of a view that change by themselves as time passes, and cost little to draw."""
    with only_looking():
        return _meters(world, player)


def _surroundings(world: World, player: Entity) -> dict[str, Any]:
    if world.where(player) is None:
        return {}
    reader = Reader(world, player)
    verbs, room_verbs = _verbs(reader)
    return {
        "place": _place(reader) | {"actions": room_verbs},
        "people": [card(world, player, person, verbs) for person in reader.people()],
        "items": piles(world, player, reader.loose(), verbs),
        "inventory": {
            "items": piles(world, player, world.items(player.id), verbs),
            "used": load_of(world, player),
            "capacity": capacity_of(world, player),
            "unit": world.game.settings.capacity_unit,
        },
        "talk": _talk(world, player),
        "question": _question(player),
        "journal": _journal(world, player),
        "map": map_of(world, player),
    }


def _verbs(reader: Reader) -> tuple[Verbs, list[dict[str, str]]]:
    """The authored verbs for each thing in reach, and buttons for those of the room."""
    verbs: dict[str, list[str]] = {}
    room = []
    for owner, verb, action in reader.actions():
        if owner is reader.here:
            room.append(button(action.label or verb.capitalize(), verb))
        else:
            verbs.setdefault(owner.id, []).append(verb)
    return verbs, room


def _place(reader: Reader) -> dict[str, Any]:
    world, here = reader.world, reader.here
    room = world.place(here)
    scene = describe_room(world, reader.player, here)
    return {
        "id": here.id,
        "name": world.name(here),
        "area": room.area if room else "",
        "scene": with_cues(scene, reader.details()),
        "exits": [_exit(reader, way, ref) for way, ref in reader.ways().items()],
    }


def _exit(reader: Reader, way: str, ref: str) -> dict[str, Any]:
    world, player, target = reader.world, reader.player, room_id(ref)
    room = world.place(reader.here)
    known = target in player.need(Explored).rooms
    return {
        "way": way,
        "label": room.exits[way].label if room else "",
        "to": world.name(target) if known else "",
        "cmd": f"go {way}",
        "closed": bool(closed(world, player, way)),
    }


def _talk(world: World, player: Entity) -> dict[str, Any]:
    talker = partner(world, player)
    replies = enumerate(options(world, player), 1)
    return {
        "with": world.name(talker) if talker else "",
        "options": [button(option.text, f"answer {index}") for index, option in replies],
    }


def _question(player: Entity) -> dict[str, Any]:
    asked = player.get(Attention) or Attention()
    return {
        "text": asked.question,
        "options": [button(choice.label, choice.command) for choice in asked.choices],
    }


def _journal(world: World, player: Entity) -> list[dict[str, str]]:
    quests = []
    for ref, state in player.need(Journal).quests.items():
        quest = world.content.find(Quest, ref)
        stage = quest.stages.get(state.stage) if quest else None
        if quest and stage:
            words = tell_of(world, player, stage.journal)
            quests.append({"name": quest.name, "text": words, "ending": state.ending})
    return quests


def _meters(world: World, player: Entity) -> dict[str, Any]:
    pressing = world.game.parser.pressing(world, player)
    return {
        "clock": {"time": world.clock, "day": world.day},
        "panels": _panels(world, player),
        "urgent": [button(capital(line), line) for line in pressing],
    }


def _panels(world: World, player: Entity) -> list[dict[str, Any]]:
    """The game's own panels, leaving out any that fail."""

    def draw(panel: Panel) -> dict[str, Any]:
        rows = panel.rows(world, player)
        shown = [{"label": r.label, "spans": list(r.spans), "gauge": r.gauge} for r in rows]
        return {"id": panel.id, "title": panel.title, "rows": shown, "pinned": panel.pinned}

    order = sorted(world.game.panels.values(), key=lambda p: (p.order, p.id))
    drawn = [world.ask(f"panel {panel.id!r}", None, draw, panel) for panel in order]
    return [panel for panel in drawn if panel]
