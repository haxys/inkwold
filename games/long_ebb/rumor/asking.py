"""Asking people what they have heard, and telling them things."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from engine.api import (
    Claim,
    Conversation,
    Entity,
    Found,
    Line,
    Match,
    Memory,
    Missing,
    Reader,
    Slot,
    Turn,
    Word,
    World,
    begin_claim,
    best_named,
    capital,
    command,
    key_words,
    one_of,
    regard,
    shift_regard,
    speak,
    strong,
    text,
    words,
)
from games.long_ebb.deeds import DeedKind, tell
from games.long_ebb.rumor.beliefs import MIN_CONFIDENCE, believe, note

WARY = -25
ANYTHING = {"rumors", "rumours", "gossip", "news", "rumor", "talk"}
"""What asks for whatever someone has heard."""


def _mentions(world: World, claim: Claim, asked: set[str]) -> int:
    said = set(words(tell(world, claim)))
    return len(asked & said)


def answer(world: World, player: Entity, npc: Entity, topic: str) -> bool:
    """Answer a question from what this NPC believes."""
    if regard(world, npc, player) <= WARY:
        speak(world, npc, player, "I've nothing to say to you.")
        return True
    asked = {w for w in words(topic) if len(w) > 2} - {"the", "about", "who", "what", "rumor"}
    if told := _heard_of(world, npc, topic, asked):
        for claim in told:
            speak(world, npc, player, _voiced(world, player, claim))
            note(world, player, replace(claim, source=npc.id, hops=claim.hops + 1))
        return True
    whom = person_named(world, asked)
    if whom is None or whom is npc:
        return False
    speak(world, npc, player, _opinion(world, npc, whom))
    return True


def _heard_of(world: World, npc: Entity, topic: str, asked: set[str]) -> list[Claim]:
    """What they believe that has most to do with a topic, or the surest of it all for *news*."""
    claims = npc.need(Memory).claims.values()
    if topic.lower().strip() in ANYTHING:
        return sorted(claims, key=lambda c: (c.confidence, c.id), reverse=True)[:2]
    fits = [(_mentions(world, claim, asked), claim.confidence, claim.id, claim) for claim in claims]
    best = max(fits, key=lambda fit: fit[:3], default=None)
    return [best[3]] if best and best[0] else []


def _voiced(world: World, player: Entity, claim: Claim) -> str:
    said = tell(world, claim, player)
    said = capital(said)
    if claim.firsthand:
        return f"{said}. I saw it myself."
    source = f" I had it from {world.name(claim.source)}." if world.get(claim.source) else ""
    if claim.confidence >= 60:
        return f"{said}. Everyone says so.{source}"
    return f"{said}, or so I heard.{source}"


def person_named(world: World, asked: set[str]) -> Entity | None:
    """Whoever the most of these words fit, so that *Cal Roe* is not *Bettany Roe*."""
    best, found = 0, None
    for npc in world.of_kind("npc"):
        fit = len(asked & set(words(world.name(npc))))
        if fit > best:
            best, found = fit, npc
    return found


def _opinion(world: World, npc: Entity, whom: Entity) -> str:
    feeling = regard(world, npc, whom)
    name = world.short(whom)
    if feeling >= 40:
        return f"{name}? I'd trust {name} with my water."
    if feeling >= 10:
        return f"{name}'s all right."
    if feeling > -10:
        return f"{name}? I see {name} about. No more than that."
    if feeling > -40:
        return f"I keep my distance from {name}."
    return f"Don't talk to me about {name}."


def _find_claim(reader: Reader, query: Sequence[Word]) -> Match:
    known = list(reader.player.need(Memory).claims.values())
    if len(query) == 1 and query[0].low.isdecimal():
        index = int(query[0].low) - 1
        if 0 <= index < len(known):
            return Found(known[index])
        return Missing("You haven't heard that many things.")
    said = [tell(reader.world, claim) for claim in known]
    asked = [word for word in key_words(query) if word not in {"how", "about"}]
    best = best_named(asked, ((index, [words]) for index, words in enumerate(said)))
    if len(best) == 1:
        return Found(known[best[0]])
    return one_of(
        best[:6],
        lambda index: (said[index], str(index + 1)),
        "You haven't heard anything like that. “Rumors” lists what you have.",
    )


def _find_person(reader: Reader, query: Sequence[Word]) -> Match:
    """Anyone in town, by name, whether or not they are here."""
    world = reader.world
    people = [*world.of_kind("npc"), *world.players()]
    named = ((person, [world.name(person)]) for person in people)
    best = best_named([w.low for w in query], named, slips=False)
    return Found(best[0]) if best else Missing("You don't know anybody called that.")


def _find_deed(reader: Reader, query: Sequence[Word]) -> Match:
    said = " ".join(w.low for w in query)
    kinds = reader.world.content.all(DeedKind)
    for ref, kind in kinds.items():
        if said in (_short(kind), ref.partition(".")[2].replace("_", " ")):
            return Found(ref)
    options = ", ".join(sorted({_short(k) for k in kinds.values()}))
    return Missing(f"You could claim that someone: {options}.", closeness=3)


def _short(kind: DeedKind) -> str:
    return (kind.alone or kind.say).replace("{who} ", "").split(" {")[0].strip(". ")


SLOTS = (
    Slot("claim", "something you have heard", _find_claim),
    Slot("person", "anyone in town", _find_person),
    Slot("deed", "something people do", _find_deed),
)


@command(
    "rumors",
    help="Go over what you have heard, and who told you.",
    verbs=["rumours", "notebook", "heard", "gossip"],
    group="Rumors",
    details="Things change as they are repeated. Compare what different people say, and check "
    "the salt where it is supposed to have happened.",
)
def rumors(turn: Turn) -> None:
    world, claims = turn.world, list(turn.player.need(Memory).claims.values())
    if not claims:
        turn.tell("You've heard nothing yet. Try “ask” someone “about rumors”.")
        return
    for index, claim in enumerate(claims, 1):
        source = world.name(claim.source) if world.get(claim.source) else "you saw it"
        said = f"{capital(tell(world, claim, turn.player))} ({source})"
        turn.show(Line("rumor", [strong(f"{index}. "), text(said)]))


@command(
    "news",
    help="Ask whoever is here what people are saying.",
    verbs=[
        "any news",
        "what's new",
        "what is new",
        "any gossip",
        "heard anything",
        "what's the news",
    ],
    group="Rumors",
    details="The same as “ask” someone “about rumors”.",
)
def news(turn: Turn) -> None:
    world, player = turn.world, turn.player
    people = turn.reader.npcs()
    if not people:
        turn.tell("There's nobody here to ask. “Rumors” goes over what you have heard already.")
        return
    talker = player.get(Conversation)
    npc = next((p for p in people if talker and talker.partner == p.id), people[0])
    if not answer(world, player, npc, "rumors"):
        speak(world, npc, player, "Nothing I'd repeat.")


@command(
    "tell",
    "{who:npc} about {claim:claim}",
    "{who:npc} that {person:person} {deed:deed}",
    help="Pass on something you have heard, or make a claim of your own.",
    group="Rumors",
    details="“tell Grete about 2” repeats an entry from your rumors. “tell Grete that Pip stole” "
    "is your own word. How far you are believed depends on what they think of you, and if a "
    "lie is found out they will think much less.",
)
def tell_(turn: Turn) -> None:
    world, player, npc = turn.world, turn.player, turn.entity("who")
    if turn.has("claim"):
        claim: Claim = turn.args["claim"]
    else:
        claim = begin_claim(world, turn.text("deed"), turn.entity("person").id, confidence=80)
        note(world, player, claim)
    if claim.subject == npc.id:
        speak(world, npc, player, "I think I'd know what I have and haven't done.")
        shift_regard(world, npc, player, -3)
        return
    trust = 60 + regard(world, npc, player) // 2
    heard = replace(
        claim,
        confidence=max(5, min(90, trust * claim.confidence // 100)),
        source=player.id,
        hops=claim.hops + 1,
    )
    world.tell(player, f"You tell {world.name(npc)} that {tell(world, claim)}.", "speech")
    if heard.confidence < MIN_CONFIDENCE + 10:
        speak(world, npc, player, "And I'm to take your word for it, am I?")
    elif believe(world, npc, heard):
        speak(world, npc, player, "Is that so? I'll remember that.")
    else:
        speak(world, npc, player, "So I've heard.")
