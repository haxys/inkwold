"""Searchable help on every command and topic."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from engine.content.definitions import Help
from engine.content.rules import passes
from engine.play.parsing.commands import Command, Turn, command
from engine.text import Line, Span, capital, closest, join, link, strong, text
from engine.world.entity import Entity
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game

STAFF_GROUPS = ("Building", "Administration")
"""Listed last, so that what every player needs comes first."""
IDLE_WORDS = {"how", "do", "i", "to", "the", "a", "an", "is"}
"""Words in a question that say nothing about what it is about."""


@dataclass(frozen=True, slots=True)
class Topic:
    """One findable piece of help, whatever its source."""

    title: str
    body: str
    words: frozenset[str]
    query: str
    command: Command | None = None

    def fits(self, query: str, wanted: Iterable[str]) -> int:
        """How well it answers a query, given as it was typed and by the words that matter."""
        points = 20 if query == self.query else 0
        if self.command and query in self.command.verbs:
            points += 15
        body = self.body.lower()
        for word in wanted:
            if word in self.words:
                points += 5
            elif closest(word, self.words, 0.8):
                points += 3
            elif word in body:
                points += 1
        return points


TYPING = Topic(
    "Typing and keys",
    "In a browser, Tab finishes what you have begun to type, and Enter does it. The up arrow "
    "brings back what you typed before. “/” takes you to the command line, Alt and M to the "
    "places you know, Alt and H to the ways out, and Alt and L to the story.\n\n"
    "With a screen reader, Settings can skip people coming and going. When something needs an "
    "answer in a hurry, it is read out ahead of everything else.",
    frozenset(
        [
            "typing",
            "keys",
            "keyboard",
            "shortcuts",
            "tab",
            "arrow",
            "screen",
            "reader",
            "accessibility",
            "blind",
        ]
    ),
    "typing and keys",
)


# --- Finding ----------------------------------------------------------------------------------


def _split(value: str) -> list[str]:
    return re.findall(r"[\w'’-]+", value.lower().replace("_", " "))


def _all_topics(world: World, player: Entity) -> Iterator[Topic]:
    yield TYPING
    commands = world.game.vocabulary.commands
    for cmd in commands.values():
        if cmd.allowed(player):
            names = {w for v in (cmd.name, *cmd.verbs) for w in v.split()}
            yield Topic(cmd.name, cmd.help, frozenset(names), cmd.name, cmd)
    for ref, topic in world.content.all(Help).items():
        names = {w for k in (topic.title, *topic.keywords, *topic.mechanics) for w in _split(k)}
        yield Topic(topic.title, topic.body, frozenset(names), topic.title.lower() or ref)
    types = commands.get("build types")
    if types and types.allowed(player):
        for kind in world.game.types.by_name.values():
            more = f"{kind.help} “build types {kind.name}” lists what one is made of."
            yield Topic(f"Building: {kind.name}", more, frozenset({kind.name}), kind.name)


def search_help(world: World, player: Entity, query: str) -> list[Topic]:
    """Topics that fit a query, best first."""
    wanted = [w for w in _split(query) if w not in IDLE_WORDS]
    if not wanted:
        return []
    ranked = [(topic.fits(query.lower(), wanted), topic) for topic in _all_topics(world, player)]
    ranked.sort(key=lambda pair: -pair[0])
    return [topic for points, topic in ranked if points]


# --- Showing ----------------------------------------------------------------------------------


def _show(world: World, player: Entity, *spans: Span, quiet: bool = False) -> None:
    world.show(player, Line("help", list(spans), "quiet" if quiet else "plain"))


def _links(topics: Iterable[tuple[str, str]]) -> list[Span]:
    return join([link(title, f"help {query}")] for title, query in topics)


def show_topic(world: World, player: Entity, topic: Topic) -> None:
    title = capital(topic.title)
    world.show(player, Line("help", [strong(title)], "notice"))
    for paragraph in topic.body.split("\n\n"):
        _show(world, player, text(" ".join(paragraph.split())))
    cmd = topic.command
    if cmd is None:
        return
    if cmd.details:
        _show(world, player, text(cmd.details))
    usage = join(([strong(form)] for form in cmd.usage), "or")
    _show(world, player, text("Type: "), *usage, text("."), quiet=True)
    if cmd.verbs:
        _show(world, player, text(f"Also understood: {', '.join(cmd.verbs)}."), quiet=True)


def _show_contents(world: World, player: Entity) -> None:
    """What there is help on, beginning with what is useful just now."""
    topics, context = world.content.all(Help).values(), world.context(player)
    world.show(player, Line("help", [strong("Help")], "notice"))
    fitting = [t for t in topics if t.when and passes(t.when, context)][:5]
    if fitting:
        links = _links((t.title, t.title.lower()) for t in fitting)
        _show(world, player, text("Useful right now: "), *links, text("."))
    world.tell(player, "Type “help” and any words to search.", "quiet")
    if links := _links((t.title, t.title.lower()) for t in topics if t.title):
        _show(world, player, strong("Topics: "), *links, text("."))
    groups: dict[str, list[str]] = {}
    for cmd in world.game.vocabulary.commands.values():
        if cmd.allowed(player):
            groups.setdefault(cmd.group, []).append(cmd.name)
    for group, names in sorted(groups.items(), key=lambda item: item[0] in STAFF_GROUPS):
        links = _links((name, name) for name in names)
        _show(world, player, strong(f"{group}: "), *links, text("."))


@command(
    "help",
    "",
    "{words:words}",
    "with|about|on {words:words}",
    help="Find out how something works.",
    verbs=["how do i", "how to", "?", "commands", "manual"],
    group="Knowing",
    details="On its own it suggests what is useful where you are. With words, it searches every "
    "command and topic.",
    examples=["help", "help talking"],
)
def help_command(turn: Turn) -> None:
    world, player = turn.world, turn.player
    if not turn.has("words"):
        _show_contents(world, player)
        return
    query = turn.text("words").strip(" ?.")
    found = search_help(world, player, query)
    if not found:
        turn.tell(f"Nothing in the help mentions “{query}”. Try a single word.")
        return
    show_topic(world, player, found[0])
    if len(found) > 1:
        others = _links((t.title, t.query) for t in found[1:5])
        _show(world, player, text("See also: "), *others, text("."), quiet=True)


def install(game: Game) -> None:
    game.add_command(help_command)
