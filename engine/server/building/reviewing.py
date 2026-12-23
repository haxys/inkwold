"""Commands for looking over what is drafted, and what there is."""

from __future__ import annotations

from datetime import UTC, datetime

from engine.content.problems import Problem
from engine.server.building.asking import building, named, show_problems
from engine.server.turns import SessionTurn
from engine.studio.review import Difference
from engine.text import Line, link, strong, text

MAX_DIFF = 200


@building(
    "build",
    help="See your drafts and what you can do with them.",
    details="Everything you change is a private draft until you publish. Start with “build "
    "create”, “build edit” or “build set”.",
)
def build(turn: SessionTurn) -> None:
    drafts = turn.studio.drafts(turn.author)
    areas = [grant.removeprefix("builder:") for grant in turn.author.grants]
    where = "anywhere" if turn.author.may_edit("*") else ", ".join(areas)
    turn.tell(f"You can build {where}. You have {len(drafts)} unpublished drafts.", "notice")
    for draft in drafts:
        verb = "delete" if draft.raw is None else ("change" if draft.base else "create")
        turn.spans(
            text(f"{verb} {draft.type} "),
            link(draft.id, f"build edit {draft.type} {draft.id}"),
        )


@building(
    "build find",
    "{query:words}",
    help="Search every kind of content.",
    verbs=["build search", "build list"],
    details="Start with a content type to search only that: “build find npc baker”.",
)
def find(turn: SessionTurn) -> None:
    query = turn.text("query")
    first, _, rest = query.partition(" ")
    types = turn.host.content.types.by_name
    kind = first if first in types else first.rstrip("s") if first.rstrip("s") in types else ""
    found = turn.studio.search(turn.author, rest if kind else query, kind)
    for entry in found:
        name = getattr(entry.definition, "name", "") or getattr(entry.definition, "title", "")
        turn.spans(
            text(f"{entry.type} "),
            link(entry.id, f"build edit {entry.type} {entry.id}"),
            text(f" — {name}" if name else ""),
        )
    if not found:
        turn.tell("Nothing matches.")


@building(
    "build check",
    help="Check your drafts for problems without publishing.",
    verbs=["build validate"],
)
def check(turn: SessionTurn) -> None:
    author, studio = turn.author, turn.studio
    _, problems = studio.candidate(author)
    problems += studio.unwritable(author)
    problems += [p for p in turn.host.problems if p.path and author.may_edit(p.path.parent.name)]
    show_problems(turn, problems)
    if not problems:
        turn.tell("No problems.", "notice")
    advise(turn, studio.advice(author))


def advise(turn: SessionTurn, advice: list[Problem]) -> None:
    for note in advice:
        turn.tell(f"Worth a look: {note.where}: {note.message}.", "quiet")


def show_differences(turn: SessionTurn, differences: list[Difference]) -> None:
    for change in differences:
        turn.show(Line("diff", [strong(f"{change.verb} {change.type} {change.id}")], "notice"))
        for line in change.lines[:MAX_DIFF]:
            turn.show(Line("diff", [text(line)]))
        if len(change.lines) > MAX_DIFF:
            turn.tell(f"… and {len(change.lines) - MAX_DIFF} more lines.", "quiet")


@building(
    "build diff",
    "",
    "{type:word} {id:word}",
    help="See exactly what your drafts would change.",
)
def diff(turn: SessionTurn) -> None:
    differences = turn.studio.differences(turn.author)
    if turn.has("type"):
        wanted = named(turn)
        differences = [d for d in differences if (d.type, d.id) == wanted]
    show_differences(turn, differences)
    if not differences:
        turn.tell("You have no such draft." if turn.has("type") else "You have no drafts.")


@building(
    "build history",
    "",
    "{number:number}",
    "{type:word} {id:word}",
    help="See who published what and when, or what one revision changed.",
)
def history(turn: SessionTurn) -> None:
    if turn.has("number"):
        show_differences(turn, turn.studio.revised(int(turn.args["number"])))
        return
    only = named(turn) if turn.has("type") else None
    revisions = turn.host.store.revisions(20, only)
    for revision in revisions:
        when = datetime.fromtimestamp(revision.at, UTC).strftime("%Y-%m-%d %H:%M")
        turn.spans(
            link(f"{revision.id}.", f"build history {revision.id}"),
            text(f" {when} UTC, {revision.author}: {revision.note}"),
        )
    if not revisions:
        turn.tell("Nothing has been published yet.")
