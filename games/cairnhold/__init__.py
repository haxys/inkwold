"""Cairnhold: a walled town in a mountain pass, and what lives outside the wall."""

from __future__ import annotations

from pathlib import Path

from engine.api import Game, GroupKind, Settings
from games.cairnhold import (
    afflictions,
    binding,
    brewing,
    fight,
    foes,
    gathering,
    making,
    pasts,
    purse,
    shadow,
    skills,
    spells,
    stories,
    trade,
    vitals,
    wrought,
)
from games.cairnhold.fight import held


def build(content: Path) -> Game:
    """Assemble the game's mechanics over a folder of content."""
    made = Game(
        "cairnhold",
        "Cairnhold",
        content,
        Settings(
            start_room="hold.gatehouse",
            tagline="The gate opens at dawn. Mind what is on the other side.",
            welcome=(
                "The pass was closed all winter. This morning they opened the gate, and you were "
                "the first one through it from the south, with nothing in your hands."
            ),
            opening_minute=8 * 60,
            ticks_per_minute=4,
            capacity=60,
            capacity_unit="lb",
            theme={"motif": "ember", "level": "you/Ember"},
        ),
    )
    made.allow_wearing(["head", "body", "feet", "neck"], held=["main hand", "off hand"])
    made.allow_errands()
    made.allow_mail(at="post")
    made.allow_groups(
        GroupKind("party", most=5, short="p", gauge="health"),
        GroupKind(
            "guild", most=50, lasting=True, short="g", bank=200, bank_at="bank", projects=True
        ),
    )
    made.allow_trades()
    made.allow_property()
    made.allow_factions()
    for part in (
        vitals,
        purse,
        skills,
        pasts,
        afflictions,
        shadow,
        fight,
        held,
        spells,
        foes,
        wrought,
        making,
        binding,
        brewing,
        gathering,
        trade,
        stories,
    ):
        part.install(made)
    return made


game = build(Path(__file__).parent / "content")
