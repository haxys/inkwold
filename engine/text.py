"""Semantic text: the renderer-neutral form of everything a player reads.

The simulation never formats output for a particular client. It produces *lines*,
each a list of *spans* that say what a piece of text is (a character, a thing, speech, a
suggested command). Each client decides how a span looks and what clicking it does.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, NotRequired, Protocol, TypedDict

SpanType = Literal["text", "ref", "cue", "cmd", "speech", "strong", "aside"]
Tone = Literal["plain", "speech", "action", "place", "notice", "warning", "quiet", "story", "error"]
"""How a line is meant. Each client decides how that looks."""


class Span(TypedDict):
    """A run of text with a meaning. ``cmd`` is what choosing the span would do."""

    t: SpanType
    v: str
    id: NotRequired[str]
    kind: NotRequired[str]
    cmd: NotRequired[str]


@dataclass(slots=True)
class Line:
    """One thing a player perceives. ``data`` carries the event's machine-readable fields."""

    kind: str
    spans: list[Span]
    tone: Tone = "plain"
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def plain(self) -> str:
        """The words alone."""
        return "".join(span["v"] for span in self.spans)


class Nameable(Protocol):
    """Anything that can stand in a sentence."""

    @property
    def id(self) -> str: ...
    @property
    def kind(self) -> str: ...


@dataclass(frozen=True, slots=True)
class Pronouns:
    subject: str
    object: str
    possessive: str
    plural: bool = False


PRONOUNS: Mapping[str, Pronouns] = {
    "they": Pronouns("they", "them", "their", plural=True),
    "she": Pronouns("she", "her", "her"),
    "he": Pronouns("he", "him", "his"),
    "it": Pronouns("it", "it", "its"),
}

_IRREGULAR = {"are": "is", "have": "has", "do": "does", "go": "goes", "were": "was"}


def conjugate(verb: str) -> str:
    """Third-person singular of a verb phrase: ``pick up`` becomes ``picks up``."""
    head, space, rest = verb.partition(" ")
    if head in _IRREGULAR:
        head = _IRREGULAR[head]
    elif re.search(r"(s|x|z|ch|sh)$", head):
        head += "es"
    elif re.search(r"[^aeiou]y$", head):
        head = head[:-1] + "ies"
    else:
        head += "s"
    return head + space + rest


def unconjugate(verb: str) -> str:
    """The other way: ``picks up`` becomes ``pick up``, as *you* would do it."""
    head, space, rest = verb.partition(" ")
    plain = {irregular: base for base, irregular in _IRREGULAR.items()}
    if head in plain:
        head = plain[head]
    elif re.search(r"(ss|x|z|ch|sh)es$", head):
        head = head[:-2]
    elif re.search(r"[^aeiou]ies$", head) and len(head) > 4:
        head = head[:-3] + "y"
    else:
        head = head.removesuffix("s")
    return head + space + rest


def text(value: str) -> Span:
    """A span of plain words."""
    return {"t": "text", "v": value}


def strong(value: str) -> Span:
    """A span that stands out."""
    return {"t": "strong", "v": value}


def link(label: str, cmd: str | None = None) -> Span:
    """Words that can be clicked to type a command."""
    return {"t": "cmd", "v": label, "cmd": cmd if cmd is not None else label}


def cue(label: str, cmd: str) -> Span:
    return {"t": "cue", "v": label, "cmd": cmd}


def speech(words: str) -> Span:
    """What somebody says, between whatever marks the client likes."""
    return {"t": "speech", "v": words}


def mention(label: str, id: str, kind: str, cmd: str = "") -> Span:
    """Someone or something to choose. Doing so looks at it, unless ``cmd`` says otherwise."""
    return {"t": "ref", "v": label, "id": id, "kind": kind, "cmd": cmd or f"look #{id}"}


def join(parts: Iterable[list[Span]], last: str = "and") -> list[Span]:
    """Join span groups as an English list: ``a, b and c``."""
    groups = list(parts)
    out: list[Span] = []
    for index, group in enumerate(groups):
        if index:
            out.append(text(f" {last} " if index == len(groups) - 1 else ", "))
        out.extend(group)
    return out


def listing(words: Iterable[str], last: str = "and") -> str:
    """Words as an English list: 'a, b and c'."""
    return "".join(span["v"] for span in join(([text(w)] for w in words), last))


def article(noun: str) -> str:
    """Prefix a common noun with *a* or *an*."""
    if re.match(r"(a|an|the|some|your|my|his|her|their)\s", noun, re.I):
        return noun
    return f"{'an' if noun[:1].lower() in 'aeiou' else 'a'} {noun}"


def pluralise(name: str) -> str:
    """The plural of a name: *sacks of flour*."""
    head, of, rest = name.partition(" of ")
    if re.search(r"\b(\w*kni|li|wi)fe$|\b(wol|hal|shel|thie|cal|loa|lea)f$", head):
        head = re.sub(r"fe?$", "ves", head)
    elif re.search(r"(s|x|ch|sh)$", head):
        head += "es"
    elif re.search(r"[^aeiou]y$", head):
        head = head[:-1] + "ies"
    else:
        head += "s"
    return head + of + rest


def capitalise(spans: list[Span]) -> list[Span]:
    """Capitalise the first letter without disturbing the rest."""
    for index, span in enumerate(spans):
        if span["v"]:
            changed = span.copy()
            changed["v"] = span["v"][0].upper() + span["v"][1:]
            return [*spans[:index], changed, *spans[index + 1 :]]
    return spans


def capital(words: str) -> str:
    """Words as they begin a sentence. Names further on keep their own capitals."""
    return words[:1].upper() + words[1:]


def closest(word: str, known: Iterable[str], cutoff: float = 0.6) -> str:
    """The known word most like one that was typed, or an empty string if none is alike enough."""
    near = difflib.get_close_matches(word, list(known), n=1, cutoff=cutoff)
    return near[0] if near else ""


def near_miss(name: str, known: Iterable[str]) -> str:
    """The end of an error message: what was probably meant, if anything is close."""
    near = closest(name, known)
    return f"; did you mean {near!r}?" if near else ""


def words(value: str) -> list[str]:
    """Lower-case word tokens, keeping ``#id`` references and hyphenated words whole."""
    return re.findall(r"#[\w.:/-]+|[\w'’-]+", value.lower())
