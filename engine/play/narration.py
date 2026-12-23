"""Turning events into lines for one viewer.

A narrator knows how an event reads; it does not know how a client will draw it. Templates
name the event's entities: ``{actor give} {the item} to {receiver}.`` reads "You give the
lamp to Mara." to the giver and "Ada gives the lamp to you." to Mara.
"""

from __future__ import annotations

from typing import cast

from engine.content.definitions import OPPOSITE, Quest
from engine.play.prose import tell_of
from engine.play.view import Narrator, View
from engine.text import Line, Tone, capitalise, speech, strong, text, unconjugate
from engine.world import events as ev

_COMPASS = set(OPPOSITE) - {"up", "down", "in", "out"}
_BEARINGS = {"fore", "aft", "forward", "port", "starboard", "upstream", "downstream"}
"""Words for a direction that take no article."""
_FROM = {
    "": "",
    "up": "from above",
    "down": "from below",
    "in": "from inside",
    "out": "from outside",
    **{way: f"from the {way}" for way in _COMPASS},
    **{way: f"from {way}" for way in _BEARINGS},
}
_TOWARD = {
    "": "away",
    "in": "inside",
    **{way: way for way in ("up", "down", "out", *_COMPASS, *_BEARINGS)},
}


def toward(way: str) -> str:
    """How leaving by an exit reads: *north*, *up*, or *by the hatch*."""
    return _TOWARD.get(way, f"by the {way}")


def from_way(way: str) -> str:
    """How arriving by an exit reads: *from the north*, *from above*, or *by the hatch*."""
    return _FROM.get(way, f"by the {way}")


def _moved(event: ev.Moved, view: View) -> Line | None:
    if view.is_reader(event.actor):
        return None
    tail = f" {way}" if (way := from_way(event.back)) else ""
    return view.line(event, f"{{actor arrive}}{tail}.", "quiet")


def _departed(event: ev.Departed, view: View) -> Line | None:
    if view.is_reader(event.actor):
        return None
    return view.line(event, f"{{actor leave}} {toward(event.way)}.", "quiet")


def _looked(event: ev.Looked, view: View) -> Line | None:
    if not view.is_reader(event.target) or view.is_reader(event.actor):
        return None
    return view.line(event, "{actor look} you over.", "quiet")


def _taken(event: ev.Taken, view: View) -> Line | None:
    refs = {"actor": event.actor or "", "item": event.item}
    source = view.world.get(event.source)
    if source and source.kind == "item":
        return view.line(event, "{actor take} {the item} from {the source}.", source=source, **refs)
    return view.line(event, "{actor take} {the item}.", **refs)


def _dropped(event: ev.Dropped, view: View) -> Line | None:
    refs = {"actor": event.actor or "", "item": event.item}
    if event.into:
        return view.line(event, "{actor put} {the item} in {the into}.", into=event.into, **refs)
    return view.line(event, "{actor set} {the item} down.", **refs)


def _put_on(event: ev.PutOn, view: View) -> Line | None:
    words = "{actor take} {the item} in hand." if event.held else "{actor put} on {the item}."
    return view.line(event, words, item=event.item)


def _took_off(event: ev.TookOff, view: View) -> Line | None:
    words = "{actor put} {the item} away." if event.held else "{actor take} off {the item}."
    return view.line(event, words, item=event.item)


def _given(event: ev.Given, view: View) -> Line | None:
    return view.line(
        event,
        "{actor give} {the item} to {receiver}.",
        "action",
        item=event.item,
        receiver=event.receiver,
    )


def _said(event: ev.Said, view: View) -> Line | None:
    verb = event.volume if event.volume in ("whisper", "shout", "ask") else "say"
    if event.words.endswith("?") and verb == "say":
        verb = "ask"
    to = "" if not event.listener else " {listener}" if verb == "ask" else " to {listener}"
    refs = {"actor": event.actor or "", "listener": event.listener}
    spans = view.phrase(f"{{actor {verb}}}{to}, ", **refs)
    return Line(event.kind, [*spans, speech(f"“{event.words}”")], "speech", event.data())


def _emoted(event: ev.Emoted, view: View) -> Line | None:
    actor = view.world.get(event.actor)
    person = view.world.person(actor) if actor else None
    if actor and person and person.visible and not view.world.can_see(view.viewer, actor):
        return None
    words, spans = event.words, capitalise(view.ref(event.actor or ""))
    is_you = spans[0]["v"] == "You"
    if is_you and event.mine:
        words = unconjugate(words)
    elif is_you:
        spans = [text(view.world.name(view.viewer))]
    ending = "" if event.words.endswith((".", "!", "?", "”", "…")) else "."
    return Line(event.kind, [*spans, text(f" {words}{ending}")], "action", event.data())


def _told(event: ev.Told, view: View) -> Line | None:
    return Line(event.kind, [text(event.words)], cast(Tone, event.tone))


def _announced(event: ev.Announced, view: View) -> Line | None:
    return Line(event.kind, [text(event.words)], cast(Tone, event.tone))


def _arrived(event: ev.Arrived, view: View) -> Line | None:
    if view.is_reader(event.actor):
        return None
    return view.line(event, "{actor wake} and looks around.", "quiet")


def _left(event: ev.Left, view: View) -> Line | None:
    return view.line(event, "{actor drift} out of notice.", "quiet")


def _quest(event: ev.QuestChanged, view: View) -> Line | None:
    quest = view.world.content.find(Quest, event.quest)
    if quest is None or event.stage not in quest.stages:
        return None
    lead = f"{quest.name}: " if not event.ending else f"{quest.name} — {event.ending}. "
    told = tell_of(view.world, view.viewer, quest.stages[event.stage].journal)
    return Line(event.kind, [strong(lead), text(told)], "notice", event.data())


ENGINE_NARRATORS: dict[type[ev.Event], Narrator] = {
    ev.Moved: _moved,
    ev.Departed: _departed,
    ev.Looked: _looked,
    ev.Taken: _taken,
    ev.Dropped: _dropped,
    ev.PutOn: _put_on,
    ev.TookOff: _took_off,
    ev.Given: _given,
    ev.Said: _said,
    ev.Emoted: _emoted,
    ev.Told: _told,
    ev.Announced: _announced,
    ev.Arrived: _arrived,
    ev.Left: _left,
    ev.QuestChanged: _quest,
}
