"""Conversations with NPCs: authored nodes, topics, and answers supplied by game systems."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from engine.content.definitions import Dialogue, Option
from engine.content.rules import passes, run
from engine.content.types import rules_in
from engine.play.carrying import carried
from engine.play.effects import Take
from engine.play.prose import fill, read_out
from engine.text import Line, link, words
from engine.world import events as ev
from engine.world.components import Conversation
from engine.world.entity import Entity
from engine.world.world import World

IDLE_WORDS = {"the", "a", "an", "your", "my", "his", "her", "their", "of"}
"""Words in a topic that say nothing about what it is."""


def partner(world: World, player: Entity) -> Entity | None:
    """Whoever the player is talking to, if they are still there."""
    talk = player.get(Conversation)
    npc = world.get(talk.partner) if talk else None
    return npc if npc and npc.place == player.place else None


def options(world: World, player: Entity) -> list[Option]:
    """What the player can say next, in order."""
    npc, talk = partner(world, player), player.get(Conversation)
    dialogue = script(world, npc) if npc else None
    if dialogue is None or talk is None or talk.node not in dialogue.nodes:
        return []
    context = world.context(player, npc)
    return [o for o in dialogue.nodes[talk.node].options if passes(o.when, context)]


def show_options(world: World, player: Entity) -> None:
    for index, option in enumerate(options(world, player), 1):
        reply = link(f"{index}. {option.text}", f"answer {index}")
        world.show(player, Line("option", [reply], "plain", {"index": index}))


def script(world: World, npc: Entity) -> Dialogue | None:
    """What was written for someone to say."""
    person = world.person(npc)
    return world.content.find(Dialogue, person.dialogue) if person else None


def speak(world: World, npc: Entity, player: Entity, said: str) -> None:
    """Have an NPC say something to a player, for anyone near to hear."""
    world.emit(ev.Said(actor=npc.id, place=npc.place, listener=player.id, words=said))


def _content(phrases: Iterable[str]) -> set[str]:
    return {word for phrase in phrases for word in words(phrase)}


@dataclass(frozen=True, slots=True)
class Talk:
    """A player and an NPC with something written for them to say to each other."""

    world: World
    player: Entity
    npc: Entity
    script: Dialogue

    @classmethod
    def between(cls, world: World, player: Entity, npc: Entity) -> Talk | None:
        """The talk they could have, or None if nothing is written for the NPC."""
        written = script(world, npc)
        return cls(world, player, npc, written) if written else None

    @property
    def going(self) -> bool:
        """Whether they are talking now."""
        return partner(self.world, self.player) is self.npc

    def begin(self, ask: bool = True) -> bool:
        """Start wherever it should start now. Returns whether there was anywhere."""
        context = self.world.context(self.player, self.npc)
        opening = next((o for o in self.script.start if passes(o.when, context)), None)
        if opening:
            self._enter(opening.go, ask)
        return opening is not None

    def _enter(self, name: str, ask: bool = True) -> None:
        """Go to a node: the NPC says its words, and ``ask`` lists the replies to them."""
        world, player, node = self.world, self.player, self.script.nodes.get(name)
        if node is None:
            player.drop(Conversation)
            return
        context = world.context(player, self.npc)
        if said := read_out(context, node.say):
            speak(world, self.npc, player, said)
        talk = player.need(Conversation)
        talk.partner, talk.node, talk.since = self.npc.id, name, world.tick
        run(node.do, context)
        if player.get(Conversation) is talk and not options(world, player):
            player.drop(Conversation)
        if ask:
            show_options(world, player)

    def reply(self, number: int) -> None:
        """Say, or do, one of the things on offer."""
        self._choose(options(self.world, self.player)[number - 1])

    def _choose(self, chosen: Option) -> None:
        world, player, npc = self.world, self.player, self.npc
        context = world.context(player, npc)
        if chosen.acts:
            did = fill(context, chosen.acts)
            world.emit(ev.Emoted(actor=player.id, place=player.place, words=did, mine=True))
        else:
            said = fill(context, chosen.text)
            world.emit(ev.Said(actor=player.id, place=player.place, listener=npc.id, words=said))
        if not chosen.go:
            player.drop(Conversation)
        run(chosen.do, context)
        if chosen.go and player.place == npc.place:
            self._enter(chosen.go)

    # --- Raising a subject --------------------------------------------------------------------

    def bring_up(self, topic: str) -> bool:
        """Say the thing that a topic is about, as if it had been picked from the list."""
        asked, context = _content([topic]) - IDLE_WORDS, self.world.context(self.player, self.npc)
        for node in self.script.nodes.values():
            for option in node.options:
                if asked & _content(option.about) and passes(option.when, context):
                    self._choose(option)
                    return True
        return False

    def answer_about(self, topic: str) -> bool:
        """Say what is written about a topic. The one that shares the most words with it wins."""
        asked, context = _content([topic]) - IDLE_WORDS, self.world.context(self.player, self.npc)
        best, chosen = 0, None
        for candidate in self.script.topics:
            overlap = len(asked & _content(candidate.words))
            if overlap > best and passes(candidate.when, context):
                best, chosen = overlap, candidate
        if chosen is None:
            return False
        if said := read_out(context, chosen.say):
            speak(self.world, self.npc, self.player, said)
        run(chosen.do, context)
        return True

    # --- Handing things over ------------------------------------------------------------------

    def wants(self, kind: str) -> bool:
        """Whether anything they could ever say would take a kind of item."""
        return _takes(self.script.nodes, kind)

    def replies_taking(self, kind: str) -> list[int]:
        """The numbers of the replies on offer that would hand over a kind of item."""
        nodes = self.script.nodes
        return [
            number
            for number, option in enumerate(options(self.world, self.player), 1)
            if _takes(option.do, kind) or (option.go in nodes and _takes(nodes[option.go].do, kind))
        ]


def _takes(rules: Any, kind: str) -> bool:
    return any(isinstance(rule, Take) and rule.item == kind for _, rule in rules_in(rules))


def offer(world: World, player: Entity, npc: Entity, item: Entity) -> bool:
    """Hand something to a person whose story asks for it, by way of that story.

    Returns False if nothing they could ever say would take it, and it is an ordinary gift.
    Otherwise it either changes hands as part of the conversation, or stays where it is.
    """
    talk, kind = Talk.between(world, player, npc), item.proto or ""
    if talk is None or not talk.wants(kind):
        return False
    before = len(carried(world, player, kind))

    def taken() -> bool:
        return len(carried(world, player, kind)) != before

    if not talk.going or not talk.replies_taking(kind):
        talk.begin(ask=False)
    fits = talk.replies_taking(kind) if talk.going and not taken() else []
    if len(fits) == 1:
        talk.reply(fits[0])
    else:
        show_options(world, player)
    if not taken():
        world.tell(player, f"You keep the {world.name(item)} for now.", "quiet")
    return True


def reply_about(world: World, player: Entity, npc: Entity, topic: str) -> bool:
    """Have someone say what they can about a topic, from their script or the game's rules."""
    talk = Talk.between(world, player, npc)
    if talk and talk.answer_about(topic):
        return True
    return any(answerer(world, player, npc, topic) for answerer in world.game.answerers)
