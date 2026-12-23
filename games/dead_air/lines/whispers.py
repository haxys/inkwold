"""Things said on the signal by nobody at the station."""

from __future__ import annotations

from pydantic import Field

from engine.api import Conditions, Definition, Effects, World, passes, run
from games.dead_air.lines.tonight import Lines, crew
from games.dead_air.shift import elapsed, once
from games.dead_air.signal import Signal, air

BETWEEN_WHISPERS = 7


class Whisper(Definition):
    """Something said on the signal by nobody at the station."""

    strength: int = Field(ge=0, le=100, description="How much of the signal it needs.")
    after: int = Field(default=0, ge=0, description="Minutes into the shift.")
    when: Conditions = ()
    words: str
    """What comes through."""
    do: Effects = Field(default=(), description="Done for everyone who hears it.")


def whisper(world: World, lines: Lines) -> None:
    """Let through the next thing the signal is strong enough to carry, if it has been a while."""
    signal = world.part(Signal)
    if world.minutes_since(lines.whispered) < BETWEEN_WHISPERS:
        return
    found = sorted(world.content.all(Whisper).items(), key=lambda item: item[1].strength)
    for ref, said in found:
        if signal.strength < said.strength or elapsed(world) < said.after:
            continue
        ready = [p for p in crew(world) if passes(said.when, world.context(p))]
        if ready and once(world, f"whisper {ref}"):
            lines.whispered = world.tick
            air(world, "signal", said.words)
            for player in ready:
                run(said.do, world.context(player))
            return
