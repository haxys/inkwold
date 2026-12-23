"""Commands for reading the compact and changing it."""

from __future__ import annotations

from collections.abc import Sequence

from engine.api import (
    Line,
    Match,
    Reader,
    Slot,
    Turn,
    Word,
    best_named,
    command,
    key_words,
    link,
    one_of,
    passes,
    strong,
    text,
)
from games.long_ebb.compact.clauses import Clause, Compact, Proposal, in_force, wording
from games.long_ebb.compact.moot import SECONDING_MINUTES, back, cry, moot_rooms


def _find_clause(reader: Reader, query: Sequence[Word]) -> Match:
    clauses = reader.world.content.all(Clause)
    return one_of(
        best_named(
            [word for word in key_words(query) if word != "on"],
            ((ref, [clause.title]) for ref, clause in clauses.items()),
        ),
        lambda ref: (clauses[ref].title, clauses[ref].title.lower()),
        "There is no such clause. “Compact” lists the ones the town has words for.",
    )


CLAUSE = Slot(
    "clause",
    "a clause of the compact",
    _find_clause,
    lambda reader: [clause.title for clause in reader.world.content.all(Clause).values()],
)


@command(
    "compact",
    help="Read the rules the town has agreed, and what is being voted on.",
    verbs=["laws", "clauses", "the compact", "rules"],
    group="Compact",
)
def compact_(turn: Turn) -> None:
    state = turn.world.part(Compact)
    turn.tell("In force:" if state.laws else "Nothing is in force. The town runs on habit.")
    for _, clause, law in in_force(turn.world):
        spans = [strong(clause.title), text(f". {wording(clause, law.number)}")]
        turn.show(Line("law", spans))
    _show_idle(turn, state)
    if state.proposal:
        clause = turn.world.content.need(Clause, state.proposal.clause)
        stage = "being voted on" if state.proposal.second else "awaiting a second"
        spans = [text("Before the moot: "), strong(clause.title), text(f", {stage}.")]
        turn.show(Line("law", spans, "notice"))
    for entry in state.record[-3:]:
        turn.tell(entry, "quiet")


def _show_idle(turn: Turn, state: Compact) -> None:
    clauses = turn.world.content.all(Clause).items()
    idle = [clause for ref, clause in clauses if ref not in state.laws]
    if idle:
        turn.tell("Could be proposed at the Moot Hall:", "quiet")
    for clause in idle:
        limits = f" (from {clause.low} to {clause.high})" if clause.high else ""
        title = link(clause.title, f"propose {clause.title}")
        words = text(f". {wording(clause, clause.usual)}{limits}")
        turn.show(Line("option", [title, words], "quiet"))


def _in_the_moot(turn: Turn) -> bool:
    if turn.here in moot_rooms(turn.world):
        return True
    turn.warn("That has to be done in the Moot Hall, where people can hear you.")
    return False


def _table(turn: Turn, ref: str, number: int, repeal: bool) -> None:
    world = turn.world
    state = world.part(Compact)
    clause = world.content.need(Clause, ref)
    if not _in_the_moot(turn):
        return
    if state.proposal:
        turn.warn("The moot takes one motion at a time. “Compact” shows what it is.")
        return
    if not repeal and not passes(clause.needs, world.context(turn.player)):
        turn.warn(clause.unready or "You haven't the standing to propose that yet.")
        return
    closes = world.tick + world.ticks(SECONDING_MINUTES)
    motion = Proposal(ref, number, turn.player.id, repeal, closes)
    state.proposal = motion
    lead = "the repeal of " if repeal else ""
    cry(
        world,
        f"The moot bell rings once. {world.name(turn.player)} proposes {lead}“{clause.title}”: "
        f"{wording(clause, number)} It needs a second.",
    )
    turn.tell("Somebody here who agrees will second it, or another player can.", "quiet")


@command(
    "propose",
    "{clause:clause}",
    "{clause:clause} at {number:number}",
    "{clause:clause} {number:number}",
    help="Put a clause to the moot.",
    group="Compact",
    details="Stand in the Moot Hall. Many clauses have a number in them, and it is yours to "
    "choose. A motion needs a second, then two hours for hands to be counted. “Ask someone about” "
    "the clause to learn which way they lean before you risk it.",
    examples=["compact"],
)
def propose(turn: Turn) -> None:
    ref = turn.text("clause")
    clause = turn.world.content.need(Clause, ref)
    number = turn.number("number") if turn.has("number") else clause.usual
    current = turn.world.part(Compact).laws.get(ref)
    if clause.high and not clause.low <= number <= clause.high:
        turn.warn(f"The moot would laugh. Choose from {clause.low} to {clause.high}.")
    elif current and current.number == number:
        turn.tell("That is already in force.")
    else:
        _table(turn, ref, number, repeal=False)


@command(
    "repeal",
    "{clause:clause}",
    help="Ask the moot to strike a clause out.",
    group="Compact",
)
def repeal(turn: Turn) -> None:
    ref = turn.text("clause")
    law = turn.world.part(Compact).laws.get(ref)
    if law is None:
        turn.tell("That isn't in force.")
        return
    _table(turn, ref, law.number, repeal=True)


@command("second", help="Second the motion before the moot.", group="Compact")
def second(turn: Turn) -> None:
    motion = turn.world.part(Compact).proposal
    if not _in_the_moot(turn):
        return
    if motion is None or motion.second:
        turn.tell("Nothing is waiting for a second.")
    elif motion.by == turn.player.id:
        turn.tell("You can't second your own motion.")
    else:
        back(turn.world, motion, turn.player)


@command(
    "vote",
    "{side:word}",
    help="Vote yes or no on the motion before the moot.",
    group="Compact",
    details="You can vote from anywhere once a motion is seconded, and change your mind until "
    "hands are counted.",
)
def vote(turn: Turn) -> None:
    motion = turn.world.part(Compact).proposal
    side = turn.text("side").lower().strip(".!")
    if motion is None or not motion.second:
        turn.tell("There's nothing to vote on.")
    elif side not in {"yes", "no", "aye", "for", "against", "nay"}:
        turn.tell("Vote yes or no.")
    else:
        motion.votes[turn.player.id] = side in {"yes", "aye", "for"}
        turn.tell("Your hand is counted.")
