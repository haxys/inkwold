"""Carrying out what a player types."""

from __future__ import annotations

from collections.abc import Mapping

from engine.play.choices import await_choice, offer_choices
from engine.play.parsing.commands import Refused, Turn
from engine.play.parsing.readings import Ask, Failed, Ready, ReadyAction, Several
from engine.play.triggers import perform
from engine.world.components import Attention, Choice
from engine.world.entity import Entity
from engine.world.world import World


def obey(world: World, player: Entity, line: str) -> bool:
    """Read one line and carry it out. Returns whether it made sense."""
    reading = world.game.parser.read(world, player, line)
    await_choice(player, "", ())
    match reading:
        case Ready(command, args):
            if command.layer == "session":
                return False
            try:
                command.run(Turn(world, player, args, line))
            except Refused as refusal:
                world.tell(player, str(refusal))
            _notice(player, args)
        case ReadyAction(owner, verb, action):
            _notice(player, {"it": owner})
            perform(world, player, owner, verb, action)
        case Several(lines):
            for part in lines:
                if not obey(world, player, part):
                    break
                world.settle()  # Arrive before looking for the next thing.
        case Ask(question, choices):
            offer_choices(world, player, question, choices)
            return False
        case Failed():
            await_choice(player, "", [Choice(s, s) for s in reading.suggestions])
            world.show(player, reading.line())
            return False
    return True


def _notice(player: Entity, args: Mapping[str, object]) -> None:
    """Keep track of what *it* and *them* would mean next."""
    last = player.need(Attention).last
    for value in args.values():
        if isinstance(value, Entity) and value is not player:
            if value.kind == "item":
                last["it"] = value.id
            elif value.kind in ("npc", "player"):
                last["person"] = value.id
