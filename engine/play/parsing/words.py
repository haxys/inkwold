"""Words as typed, and how well they fit the names of things."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from engine.text import closest

ARTICLES = {"the", "a", "an", "some", "my", "this", "that", "of"}
PREPOSITIONS = {"at", "in", "on", "to", "into", "inside", "with", "from"}
EXACT = 10
"""What a word scores for being just what something is called, and not only part of it."""


@dataclass(frozen=True, slots=True)
class Word:
    """One typed word: as typed, and folded for matching."""

    raw: str
    low: str


def split(line: str) -> list[Word]:
    return [Word(w, w.lower().strip('.,!?;:"“”') or w) for w in line.split()]


def unsplit(words: Iterable[Word]) -> str:
    """The words as they were typed."""
    return " ".join(w.raw for w in words)


def key_words(query: Iterable[Word]) -> list[str]:
    """The words that say which thing is meant, folded."""
    return [w.low for w in query if w.low not in ARTICLES]


def without_prepositions(query: Sequence[Word]) -> Sequence[Word]:
    """“at the lamp” as “the lamp”. The last word stays, whatever it is."""
    while len(query) > 1 and query[0].low in PREPOSITIONS:
        query = query[1:]
    return query


def quoted(query: Sequence[Word]) -> str:
    """What was asked for, as it can be said back: “at the lamp” is “lamp”."""
    return unsplit(without_prepositions([w for w in query if w.low not in {"the", "a", "an"}]))


# --- Scoring ----------------------------------------------------------------------------------


def tokens(name: str) -> set[str]:
    """The words of a name that could be used to ask for it."""
    return {w for w in re.findall(r"[\w'’-]+", name.lower()) if w not in ARTICLES}


def _singulars(word: str) -> set[str]:
    """What a word might be the plural of: *knives* of *knife*, *berries* of *berry*."""
    endings = {"s": ("",), "es": ("",), "ies": ("y",), "ves": ("f", "fe", "ff")}
    return {
        word.removesuffix(ending) + single
        for ending, singles in endings.items()
        if word.endswith(ending) and len(word) - len(ending) > 1
        for single in singles
    } - {word[:2]}


def _closeness(word: str, vocabulary: set[str], fuzzy: bool) -> int:
    if word in vocabulary:
        return 4
    if _singulars(word) & vocabulary:
        return 3
    if len(word) >= 3 and any(v.startswith(word) for v in vocabulary):
        return 2
    if fuzzy and len(word) >= 4 and closest(word, vocabulary, 0.74):
        return 1
    return 0


def score(query: Sequence[str], names: Iterable[str], fuzzy: bool) -> int:
    """How well words name something. 0 means they do not."""
    best = 0
    joined = " ".join(query)
    for name in names:
        vocabulary = tokens(name)
        parts = [_closeness(word, vocabulary, fuzzy) for word in query]
        if parts and all(parts):
            whole = joined == " ".join(w for w in name.lower().split() if w not in ARTICLES)
            best = max(best, sum(parts) + (EXACT if whole else 0))
    return best


def best_named[T](
    query: Sequence[str], named: Iterable[tuple[T, Iterable[str]]], slips: bool = True
) -> list[T]:
    """Whatever the words fit best, given everything and the names it goes by.

    More than one means that they fit equally well. Slips are only forgiven when nothing fits
    without, and never if ``slips`` is false.
    """
    named = [(thing, tuple(names)) for thing, names in named]
    for fuzzy in (False, True) if slips else (False,):
        scored = [(score(query, names, fuzzy), thing) for thing, names in named]
        top = max((s for s, _ in scored), default=0)
        if top:
            return [thing for s, thing in scored if s == top]
    return []
