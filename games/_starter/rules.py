"""A rule of your own: people can whistle, and the world can tell that they have.

Delete this file, and its two lines in ``__init__.py``, if YAML is all you need. Take ``whistle``
out of ``content/start/help.yaml`` and ``whistled`` out of ``rooms.yaml`` as well.
"""

from dataclasses import dataclass

from engine.api import Component, Condition, Event, Game, Line, RuleContext, Turn, View, command


@dataclass(slots=True)
class Whistler(Component):
    """What the world remembers about someone. It is saved with them."""

    times: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Whistled(Event):
    """Something that happened. Everyone who is there reads it in their own words."""

    kind = "whistled"


def narrate(event: Whistled, view: View) -> Line:
    return view.line(event, "{actor whistle} three notes.")


@command("whistle", help="Whistle, and see who answers.", group="Doing")
def whistle(turn: Turn) -> None:
    turn.player.need(Whistler).times += 1
    turn.world.emit(Whistled(actor=turn.player.id, place=turn.here.id))


class HasWhistled(Condition):
    """The player has whistled at least once."""

    def test(self, ctx: RuleContext) -> bool:
        whistler = ctx.actor.get(Whistler) if ctx.actor else None
        return whistler is not None and whistler.times > 0


def install(game: Game) -> None:
    game.add_component("whistler", Whistler)
    game.add_event(Whistled, narrate)
    game.add_command(whistle)
    game.add_condition("whistled", HasWhistled)
    game.add_mechanic("whistling", "People can whistle, and something whistles back.")
