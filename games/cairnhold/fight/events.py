"""What happens in a fight, and how it reads."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Event, Line, View


@dataclass(frozen=True, slots=True, kw_only=True)
class Struck(Event):
    """A blow was aimed at someone. ``how`` is hit, blocked, dodged or missed."""

    kind = "struck"
    target: str
    verb: str
    harm: int = 0
    how: str = "hit"
    lesson: str = ""
    """What would have stopped it, for whoever it landed on."""

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


@dataclass(frozen=True, slots=True, kw_only=True)
class Squared(Event):
    """Someone got ready: ``how`` is attack, block or dodge."""

    kind = "squared"
    how: str
    target: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Shoved(Event):
    """Someone was shoved. ``worked`` says whether it put them off a blow."""

    kind = "shoved"
    target: str
    worked: bool
    more: int = 0
    """How many more people have to shove it as well."""

    def subjects(self) -> tuple[str, ...]:
        return (self.target,)


LESSONS = {
    "shove": "A shove would have stopped that.",
    "block": "You could have blocked that.",
    "dodge": "No guard would have stopped that. Dodge it.",
}


def narrate_blow(event: Struck, view: View) -> Line:
    mine = view.is_reader(event.target)
    if event.how == "dodged":
        words = "{target dodge} {actor}."
    elif event.how == "blocked":
        words = f"{{target catch}} {{actor's}} blow on a raised guard for {event.harm}, "
        words += "knocking {actor them} off balance."
    else:
        words = f"{{actor {event.verb}}} {{target}} for {event.harm}."
        if event.verb == "take":
            words = f"{{actor take}} {{target}} unawares, for {event.harm}."
        if mine and event.lesson:
            words += f" {LESSONS[event.lesson]}"
    warn = mine and event.how in {"hit", "missed"}
    return view.line(event, words, "warning" if warn else "action", target=event.target)


def narrate_stance(event: Squared, view: View) -> Line:
    words = {
        "attack": "{actor go} for {target}.",
        "block": "{actor get} {actor their} guard up.",
        "dodge": "{actor get} ready to move.",
    }[event.how]
    return view.line(event, words, "action", target=event.target)


def narrate_shove(event: Shoved, view: View) -> Line:
    words = "{actor shove} {target}"
    words += ", and {target stagger}." if event.worked else ", to no effect."
    if event.more:
        count = "One more" if event.more == 1 else f"{event.more} more"
        words = f"{{actor shove}} {{target}}, and it rocks. {count} of you would do it."
    if view.is_reader(event.target):
        words = "{actor shove} {target}."
    return view.line(event, words, "action", target=event.target)
