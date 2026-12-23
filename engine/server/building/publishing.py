"""Commands for making drafts real, and for taking that back."""

from __future__ import annotations

from collections.abc import Callable

from engine.server.building.asking import building, show_problems
from engine.server.building.reviewing import advise
from engine.server.turns import SessionTurn
from engine.studio.author import Rejected
from engine.studio.studio import Published
from engine.text import link, strong, text


def _make_live(turn: SessionTurn, verb: str, make: Callable[[], Published]) -> bool:
    """Bring what ``make`` publishes into the world, or say what is wrong with it."""
    try:
        published = make()
    except Rejected as refusal:
        turn.tell(str(refusal), "warning")
        show_problems(turn, refusal.problems)
        return False
    turn.host.released(published)
    count = len(published.changes)
    things = "1 change" if count == 1 else f"{count} changes"
    turn.spans(
        strong(f"{verb} {things} as revision {published.revision}. "),
        text("Everyone can see it now. "),
        link("undo", f"build undo {published.revision}"),
    )
    return True


@building(
    "build publish",
    "",
    "{note:words}",
    help="Make your drafts live for everyone.",
    details="All your drafts are checked together, written to the content files and applied to "
    "the running world. A note is kept in the history.",
    examples=["build publish"],
)
def publish(turn: SessionTurn) -> None:
    advice = turn.studio.advice(turn.author)
    if _make_live(turn, "Published", lambda: turn.studio.publish(turn.author, turn.text("note"))):
        advise(turn, advice)


@building(
    "build undo",
    "",
    "{number:number}",
    help="Undo your last publication, or a numbered one.",
    verbs=["build revert"],
)
def undo(turn: SessionTurn) -> None:
    number = int(turn.args["number"]) if turn.has("number") else None
    _make_live(turn, "Undid", lambda: turn.studio.undo(turn.author, number))
