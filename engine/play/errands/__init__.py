"""Errands: small jobs that people keep having, never quite the same twice running.

A quest is a story, and happens once. An errand is a pattern. Whoever gives it fills in what is
wanted and how many, and makes up another when it is done. Called by ``Game.allow_errands``, so
that games without any have no words for them.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from engine.content.rules import Goal, passes
from engine.play.errands.commands import accept, decline, give_up, jobs, offers, work
from engine.play.errands.dealing import awaits, discuss, receive, take_back
from engine.play.errands.definition import BRING, DELIVER, ERRAND, VISIT, Errand
from engine.play.errands.offers import given_by
from engine.play.errands.rules import HasDone, OfferWork
from engine.play.errands.work import Errands, entries, under_way
from engine.play.panels import Panel, Row
from engine.play.parsing.slots import choice_slot
from engine.play.view import View
from engine.text import Line, link, strong, text
from engine.world.entity import Entity
from engine.world.events import ErrandChanged, Event, Moved
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


# --- As things happen -------------------------------------------------------------------------


def _count(world: World, event: Event) -> None:
    for goal in world.game.rules.goals.values():
        if goal.event is None or goal.counts is None or not isinstance(event, goal.event):
            continue
        for id, what, amount in goal.counts(world, event):
            who = world.get(id)
            if who and who.kind == "player":
                _credit(world, who, goal, what, amount)


def _credit(world: World, who: Entity, goal: Goal, what: str, amount: int) -> None:
    for each in under_way(world, who):
        wanted, job = getattr(each.task, goal.needs[0]), each.job
        if each.errand.goal == goal.name and wanted == what and job.done < job.count:
            job.done = min(job.count, job.done + amount)
            each.show()


def _visited(world: World, event: Moved) -> Iterator[tuple[str, str, int]]:
    if event.actor and event.place:
        yield event.actor, event.place.removeprefix("room/"), 1


def _tidy(world: World) -> None:
    """Let go of work whose errand is gone from the content, or no longer has that task."""
    for who in world.of_kind("player"):
        state = who.get(Errands)
        if state is None:
            continue
        kept = {each.ref for each in under_way(world, who)}
        for ref in [ref for ref in state.jobs if ref not in kept]:
            take_back(world, state.jobs.pop(ref))
        for ref in [ref for ref in state.offers if world.content.find(Errand, ref) is None]:
            del state.offers[ref]


# --- Where else it shows ----------------------------------------------------------------------


def _asked(world: World, who: Entity, npc: Entity, topic: str) -> bool:
    words = topic.lower().removeprefix("some ").removeprefix("any ").removeprefix("a ")
    return words in {"work", "job", "jobs", "errand", "errands"} and discuss(world, who, npc)


def _beside(world: World, viewer: Entity, target: Entity) -> list[str]:
    if target.kind != "npc":
        return []
    context = world.context(viewer)
    gives = any(passes(errand.when, context) for _, errand in given_by(world, target))
    return ["work"] if gives or any(awaits(w, target) for w in under_way(world, viewer)) else []


def _rows(world: World, player: Entity) -> list[Row]:
    return [
        Row(
            e.name,
            (
                text(f"{e.words} "),
                link("Hint", f"hint {e.name}"),
                text(" "),
                link("Give up", f"give up {e.name}"),
            ),
        )
        for e in entries(world, player)
    ]


def _changed(event: ErrandChanged, view: View) -> Line:
    words = {"taken": "You take it on.", "done": "Done.", "given up": "You let it go."}
    spans = [strong(event.name), text(f": {words[event.how].lower()}")]
    return Line(event.kind, spans, "notice", event.data())


def install(game: Game) -> None:
    game.add_event(ErrandChanged, _changed)
    game.add_content_type(ERRAND)
    game.add_component("errands", Errands)
    for goal in (
        Goal(BRING, "Bring {what}.", ("item",)),
        Goal(DELIVER, "Deliver {what} to {whom}.", ("item", "npc")),
        Goal(VISIT, "Go to {what}.", ("room",), Moved, _visited),
    ):
        game.rules.add_goal(goal)
    game.add_slot(choice_slot("offer", "some work", offers, "Nobody here is offering “{}”."))
    game.add_slot(choice_slot("job", "some work", jobs, "You have no work on called “{}”."))
    for each in (work, accept, decline, give_up):
        game.add_command(each)
    game.add_effect("offer_work", OfferWork)
    game.add_condition("done_work", HasDone)
    game.on(Event, _count)
    game.on_content(_tidy)
    game.add_taker(receive)
    game.add_answerer(_asked, first=True)
    game.add_offers(_beside)
    game.add_panel(Panel("work", "Work", _rows, order=5))
    game.add_mechanic("errands", "People always have small jobs, and never quite the same one.")


__all__ = ["ERRAND", "Errand", "Errands", "entries", "install"]
