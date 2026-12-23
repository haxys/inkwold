"""A forgiving command parser.

Commands declare verbs and forms such as ``{item:held} to {who:character}``. Reading a line
tries content-defined actions first, then every command whose verb fits, and keeps the
best outcome: ready to run, unsure and needing a question, or not understood with a
suggestion. The parser only reads state; running a command is the caller's job.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterable, Sequence

from engine.content.definitions import Action
from engine.play.parsing.answers import full_reply, in_company, loose_reply, open_answer
from engine.play.parsing.completion import completions
from engine.play.parsing.fitting import Fitting
from engine.play.parsing.nouns import Found, Missing, find_exit, is_named, is_way, match_thing
from engine.play.parsing.reader import Reader
from engine.play.parsing.readings import (
    Ask,
    Failed,
    Reading,
    Ready,
    ReadyAction,
    Several,
    better,
)
from engine.play.parsing.vocabulary import Vocabulary
from engine.play.parsing.words import (
    ARTICLES,
    PREPOSITIONS,
    Word,
    key_words,
    score,
    split,
    unsplit,
    without_prepositions,
)
from engine.text import closest
from engine.world.components import Choice, Conversation
from engine.world.entity import Entity, only_looking
from engine.world.world import World

MAX_INPUT = 500
"""How much a player may type at once."""
MAX_LINE = 4_000
"""How much a builder may."""
SLIP = 0.8
"""How alike a word and a verb must be for one to be taken as a slip in the other."""
MAX_STEPS = 6
"""How many things one line can ask for."""
MISUSE = 1
"""How close a line came if it only began with a verb. It may be a slip in a longer one."""

_POLITE = re.compile(
    r"^(?:(?:please|now|then|ok|okay|and|just|let me|let's|lets|i want to|i'd like to|"
    r"i would like to|i will|i'll|i|can i|could i|may i|can you|could you|would you|"
    r"try to|try and|go and)\s+)+(?=\S)",
    re.I,
)
_PLEASE = re.compile(r"[,\s]+please[.!?]*$", re.I)
_JOINS = re.compile(
    r"\s*(?:[,;]\s*(?:and\s+then|then|and)?|\band\s+then\b|\bthen\b|\band\b)\s+", re.I
)
_TAIL = re.compile(r"\s(?:to|in|into|inside|on|onto|from|with)\s.+$", re.I)

type Replies = Callable[[World, Entity], Sequence[str]]
"""What a player could say next to whoever they are talking to."""
type Urgent = Callable[[World, Entity], Iterable[str]]
"""``(world, player) -> lines`` that someone may need to type in a hurry just now."""


class Parser:
    def __init__(self, vocabulary: Vocabulary) -> None:
        self.vocabulary = vocabulary
        self.urgent: list[Urgent] = []
        self.replies: Replies = lambda world, player: ()

    # --- Entry point --------------------------------------------------------------------------

    def read(self, world: World, player: Entity, line: str) -> Reading:
        """What a line asks for, in the world as it is now."""
        reader = Reader(world, player)
        line = _unquoted(line.strip()[:MAX_LINE])
        if not line:
            return Failed("Say or do something. Try", ("look", "help"))
        line = self._answer(reader, line) or line
        reading = self._attempt(reader, split(line))
        if isinstance(reading, (Ready, ReadyAction)):
            return reading
        polite = _PLEASE.sub("", _POLITE.sub("", line)) or line
        if polite != line:
            gentler = self._attempt(reader, split(polite))
            if not (isinstance(gentler, Failed) and isinstance(reading, Ask)):
                reading = gentler
        if not isinstance(reading, Failed):
            return reading
        if reading.closeness == 0 and (reply := self._loosely(reader, line)):
            return self._attempt(reader, split(reply))
        return self._several(reader, polite) or reading

    def complete(self, world: World, player: Entity, line: str, limit: int = 8) -> list[str]:
        """Whole lines that could continue what has been typed so far."""
        line = line.lstrip()[:MAX_LINE]
        with only_looking():
            pressing = [p for p in self.pressing(world, player) if p.startswith(line.lower())]
            if line and pressing:
                return pressing[:limit]
            return completions(self.vocabulary, Reader(world, player), line)[:limit]

    def pressing(self, world: World, player: Entity) -> list[str]:
        """What someone may need to type in a hurry just now."""
        return [line for urgent in self.urgent for line in urgent(world, player)]

    # --- Answers ------------------------------------------------------------------------------

    def _answer(self, reader: Reader, line: str) -> str | None:
        world, player = reader.world, reader.player
        if in_company(world, player) and (reply := full_reply(self.replies(world, player), line)):
            return reply
        return open_answer(world, player, line)

    def _loosely(self, reader: Reader, line: str) -> str | None:
        """In a conversation, words close to an option choose it."""
        talk = reader.player.get(Conversation)
        if talk is None or not talk.partner:
            return None
        return loose_reply(self.replies(reader.world, reader.player), line)

    # --- Several things at once ---------------------------------------------------------------

    def _several(self, reader: Reader, line: str) -> Several | None:
        """“Take the lamp and the rope” and “south, then look”, if the first part makes sense."""
        parts = [p.strip() for p in _JOINS.split(line) if p and p.strip()]
        if not 2 <= len(parts) <= MAX_STEPS:
            return None
        verbs = [self._verb_of(reader, part) for part in parts]
        first = self._attempt(reader, split(parts[0]))
        if isinstance(first, Failed):
            if first.closeness > MISUSE and all(verbs):
                return Several(tuple(parts))  # The first will say what is wrong with it.
            tail = _TAIL.search(parts[-1])
            if tail is None:
                return None
            # “Put the lamp and the rope in the crate”: where they go was said only once.
            parts = [*(p + tail[0] for p in parts[:-1]), parts[-1]]
            if isinstance(self._attempt(reader, split(parts[0])), Failed):
                return None
            verbs = [self._verb_of(reader, part) for part in parts]
        if verbs[0] is None:
            return None
        lines, verb = [], verbs[0]
        for part, own in zip(parts, verbs, strict=True):
            verb = own or verb
            lines.append(part if own else f"{verb} {part}")
        return Several(tuple(lines))

    def _verb_of(self, reader: Reader, line: str) -> str | None:
        """The words of a line that say what to do, or None if it only names something."""
        words = split(line)
        said = [w.low for w in words]
        known = [v for v, c in self.vocabulary.begun(reader.player, said) if c.layer == "world"]
        fits = [*known, *_offered(reader, said)]
        if fits:
            return " ".join(max(fits, key=lambda verb: len(verb)))
        # A direction may lead on from somewhere this line has not reached yet.
        if len(words) == 1 and (
            is_way(reader.world.content, said[0]) or isinstance(find_exit(reader, words), Found)
        ):
            return line
        return None

    # --- One thing ----------------------------------------------------------------------------

    def _attempt(self, reader: Reader, words: Sequence[Word]) -> Reading:
        if not words:
            return Failed("I didn't catch that.")
        best = self._authored(reader, words)
        if isinstance(best, ReadyAction):
            return best
        slots = self.vocabulary.slots
        for verb, command in self.vocabulary.begun(reader.player, [w.low for w in words]):
            size = len(verb)
            best = better(best, Fitting(reader, command, slots).fit(words[:size], words[size:]))
            if isinstance(best, Ready):
                return best
        if isinstance(best, Failed) and best.closeness == MISUSE:
            return self._slip_in_second(reader, words) or best
        return best or self._way(reader, words) or self._unknown(reader, words)

    def _authored(self, reader: Reader, words: Sequence[Word]) -> Reading | None:
        """A verb that content gives to something in reach."""
        fits = [
            (owner, verb, action)
            for owner, verb, action in reader.actions()
            if _asks_for(reader, words, owner, verb, action)
        ]
        # Things of a kind are the same to the player, so the first of them will do.
        distinct = {(o.proto or o.id, v): (o, v, a) for o, v, a in reversed(fits)}
        if not distinct:
            return None
        if len(distinct) == 1:
            return ReadyAction(*next(iter(distinct.values())))
        choices = tuple(
            Choice(a.label or v, v)
            if o.kind == "room"
            else Choice(f"{v} {reader.world.label(o)}", f"{v} #{o.id}")
            for o, v, a in distinct.values()
        )
        return Ask("Which do you mean?", choices)

    def _slip_in_second(self, reader: Reader, words: Sequence[Word]) -> Failed | None:
        """“build pubish” is a slip in “build publish”, and not a misuse of “build”."""
        if len(words) < 2:
            return None
        first, second, *rest = words
        family = {
            verb[1]
            for verb, _ in self.vocabulary.open_to(reader.player)
            if len(verb) > 1 and verb[0] == first.low
        }
        near = closest(second.low, sorted(family), 0.7)
        if not near or near == second.low:
            return None
        meant = " ".join([first.low, near, *(w.raw for w in rest)])
        return Failed(f"I don't follow “{first.low} {second.raw}”.", (meant,), closeness=1)

    def _way(self, reader: Reader, words: Sequence[Word]) -> Reading | None:
        """A way out needs no verb."""
        way = find_exit(reader, words)
        if isinstance(way, Found) and "go" in self.vocabulary.commands:
            return Ready(self.vocabulary.commands["go"], {"way": way.value})
        if isinstance(way, Missing) and way.closeness:
            return Failed(way.message, closeness=2)
        return None

    # --- Nothing that makes sense -------------------------------------------------------------

    def _unknown(self, reader: Reader, words: Sequence[Word]) -> Reading:
        seen = match_thing(reader, words)
        if isinstance(seen, Found) and "look" in self.vocabulary.commands:
            return Ready(self.vocabulary.commands["look"], {"thing": seen.value})
        said = unsplit(words)
        if said.isdecimal():
            return Failed(
                "There is nothing to choose by number just now. Numbers answer a question, or "
                "pick a reply when you are talking to someone."
            )
        shown = said if len(said) < 60 else said[:57] + "…"
        return (
            self._misspelt(reader, words, shown)
            or self._misused(reader, words)
            or Failed(
                f"I don't follow “{shown}”. Describe one action, such as “look at” or “talk to”"
                " something here, or type “help”."
            )
        )

    def _misspelt(self, reader: Reader, words: Sequence[Word], shown: str) -> Failed | None:
        """A slip in the verb, with the lines that may have been meant."""
        typed, rest = words[0].low, unsplit(words[1:])
        verbs = {" ".join(verb) for verb, _ in self.vocabulary.open_to(reader.player)}
        verbs |= {verb for _, verb, _ in reader.actions()}
        near = difflib.get_close_matches(typed, sorted(verbs), n=3, cutoff=0.7)
        likely = [f"{verb} {rest}".strip() for verb in near if verb != typed]
        if works := tuple(line for line in likely if self._would_work(reader, line)):
            return Failed(f"I don't follow “{shown}”.", works[:2])
        if likely and rest and difflib.SequenceMatcher(None, near[0], typed).ratio() >= SLIP:
            # The verb is only misspelt, so say what is wrong with the rest.
            meant = self._attempt(reader, split(likely[0]))
            if isinstance(meant, Failed) and meant.closeness > MISUSE:
                return meant
        return None

    def _misused(self, reader: Reader, words: Sequence[Word]) -> Failed | None:
        """Something in sight, with a verb it has no answer for."""
        rest = without_prepositions(words[1:])
        if not rest or rest[0].low in PREPOSITIONS:
            return None
        match = match_thing(reader, rest)
        if not isinstance(match, Found):
            return None
        thing, typed = match.value, unsplit(rest)
        offers = [f"look at {typed}"]
        if isinstance(thing, Entity):
            name = reader.world.name(thing)
            named = f"the {name}" if thing.kind == "item" else name
            offers += [f"{v} {typed}" for owner, v, _ in reader.actions() if owner is thing]
            offers += [f"talk to {typed}"] if thing.kind == "npc" else []
        else:
            named = f"the {typed}" if rest[0].low != "the" else typed
        works = tuple(offer for offer in offers if self._would_work(reader, offer))[:3]
        return Failed(f"I don't know how to “{words[0].raw}” {named}.", works)

    def _would_work(self, reader: Reader, line: str) -> bool:
        typed = split(line)
        said = [w.low for w in typed]
        known = any(self.vocabulary.begun(reader.player, said)) or bool(_offered(reader, said))
        return known and not isinstance(self._attempt(reader, typed), Failed)


def _offered(reader: Reader, said: Sequence[str]) -> list[list[str]]:
    """The verbs that things in reach have of their own, of those that a line begins with."""
    names = [name.split() for _, verb, a in reader.actions() for name in (verb, *a.aliases)]
    return [verb for verb in names if said[: len(verb)] == verb]


def _unquoted(line: str) -> str:
    """“'hello” is said, and “:waves” is done."""
    if len(line) > 1 and line[0] in "'\"“":
        return "say " + line[1:].strip("\"”' ")
    return "emote " + line[1:] if len(line) > 1 and line[0] == ":" else line


def _asks_for(
    reader: Reader, words: Sequence[Word], owner: Entity, verb: str, action: Action
) -> bool:
    """Whether a line asks for an authored verb, by its label or by its name and its owner's."""
    label = [w for w in action.label.lower().split() if w not in ARTICLES]
    if action.label and key_words(words) == label:
        return True
    for name in (verb, *action.aliases):
        parts = name.lower().split()
        if [w.low for w in words[: len(parts)]] != parts:
            continue
        rest = [w for w in words[len(parts) :] if w.low not in {"at", "to", "on", "with"}]
        nouns = key_words(rest)
        if not nouns:
            return True
        if owner.kind != "room":
            named = is_named(reader, rest, owner)
        else:
            scenery = [name for detail in reader.details() for name in detail.names]
            named = score(nouns, [action.label, *scenery], True) > 0
        if named:
            return True
    return False
