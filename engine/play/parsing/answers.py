"""Lines that answer something: a number, *yes*, or the words of a reply on offer."""

from __future__ import annotations

import re
from collections.abc import Sequence

from engine.play.parsing.words import tokens
from engine.world.components import Attention, Conversation
from engine.world.entity import Entity
from engine.world.world import World

GOODBYES = {"bye", "goodbye", "bye bye", "farewell", "leave", "end conversation"}
YES = {"yes", "y", "yeah", "yep", "ok", "sure"}


def in_company(world: World, player: Entity) -> bool:
    """Whether the player is in a conversation with someone who is still there."""
    talk = player.get(Conversation)
    other = world.get(talk.partner) if talk else None
    return other is not None and other.place == player.place


def open_answer(world: World, player: Entity, line: str) -> str | None:
    """The command that a line stands for, if it answers an open question or ends a talk."""
    attention = player.get(Attention)
    said = line.lower().strip(" .!?")
    talking = in_company(world, player)
    if talking and said in GOODBYES:
        return "stop"
    if talking and said.isdecimal() and not (attention and attention.question):
        # Numbers belong to the replies on screen, not to a suggestion made since.
        return f"answer {said}"
    if attention is None or not attention.choices:
        # Someone who was talking and has walked off is worth saying so about.
        return f"answer {said}" if said.isdecimal() and player.get(Conversation) else None
    choices = attention.choices
    if said.isdecimal() and 1 <= int(said) <= len(choices):
        return choices[int(said) - 1].command
    if said in YES and len(choices) == 1:
        return choices[0].command
    words = [w for w in re.findall(r"[\w'’-]+", said) if w not in {"the", "a", "an", "one"}]
    if not words or len(words) > 4:
        return None
    fits = [c for c in choices if all(w in tokens(c.label) for w in words)]
    return fits[0].command if len(fits) == 1 else None


def full_reply(replies: Sequence[str], line: str) -> str | None:
    """Typing out one of the replies on offer in full."""
    said = _plain(line)
    return next((f"answer {i}" for i, r in enumerate(replies, 1) if _plain(r) == said), None)


def loose_reply(replies: Sequence[str], line: str) -> str | None:
    """Words close to one reply, and closer to it than to any other."""
    wanted = {w for w in re.findall(r"[\w'’]+", line.lower()) if len(w) > 2}
    if not wanted:
        return None
    shares = [len(wanted & tokens(reply)) / len(wanted) for reply in replies]
    best = max(shares, default=0)
    return f"answer {shares.index(best) + 1}" if best >= 0.5 and shares.count(best) == 1 else None


def _plain(line: str) -> str:
    return " ".join(re.findall(r"[\w'’]+", line.lower()))
