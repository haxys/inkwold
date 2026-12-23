"""The microphone, and what it picks up."""

from __future__ import annotations

from engine.api import Said, Turn, World, command
from games.dead_air.board.desk import STUDIO, at_board
from games.dead_air.signal import VOICE_COVERS, VOICE_PUSHES, Signal, air, push


@command(
    "mic",
    help="Open or close the microphone.",
    verbs=["mike", "microphone", "open mic", "close mic", "open the mic", "close the mic"],
    group="On the air",
    details="While it is open, everything anyone says in the studio goes out. A live voice is "
    "what keeps the signal clean. “Say” something.",
)
def mic(turn: Turn) -> None:
    if not at_board(turn):
        return
    signal = turn.world.part(Signal)
    signal.open_mic = not signal.open_mic
    turn.tell(
        "The red light comes on. Say something."
        if signal.open_mic
        else "The red light goes off. You can swear now.",
        "notice",
    )


def overhear(world: World, event: Said) -> None:
    """Put what is said beside an open microphone, or by a caller who is patched in, on air."""
    signal, speaker = world.part(Signal), world.get(event.actor)
    studio = world.room(STUDIO)
    if speaker is None or studio is None or event.place != studio.id:
        return
    patched = speaker.id == signal.patched
    if not signal.open_mic and not patched:
        return
    if signal.voice_until <= world.tick:
        push(world, -VOICE_PUSHES)
    signal.voice_until = world.tick + world.ticks(VOICE_COVERS)
    air(world, "call" if patched else "voice", event.words, speaker)
