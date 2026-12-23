"""A game: everything one package plugs into the engine.

A game package exports ``game = Game(...)`` and registers its own content types, rules,
components, events, commands and systems on it. The engine never imports a game.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Literal, get_args

from engine.content.contentset import ContentSet, ContentTypes
from engine.content.definitions import ENGINE_TYPES
from engine.content.files import Root
from engine.content.problems import Problem
from engine.content.rules import Condition, Effect, Goal, GroupKind, RuleBook
from engine.content.types import ContentType
from engine.game import checks
from engine.game.extensions import (
    Answer,
    Caution,
    Describer,
    Farewell,
    Guard,
    Guarded,
    Handler,
    Job,
    Lender,
    Mechanic,
    Money,
    Offers,
    Remark,
    Settler,
    System,
    Taker,
    Welcome,
    Witness,
)
from engine.game.reactions import Reactions
from engine.game.settings import Settings
from engine.play.narration import ENGINE_NARRATORS
from engine.play.panels import Panel
from engine.play.parsing.commands import Command
from engine.play.parsing.parser import Parser, Urgent
from engine.play.parsing.slots import ENGINE_SLOTS, Slot
from engine.play.parsing.vocabulary import Vocabulary
from engine.play.view import Narrator, View
from engine.text import Line
from engine.world.components import ENGINE_COMPONENTS
from engine.world.entity import Component, ComponentTypes, Entity
from engine.world.events import ENGINE_EVENTS, Event

if TYPE_CHECKING:
    from engine.play.numbers import Gauge
    from engine.play.tasks import TaskStep
    from engine.world.world import World


LIBRARY = Path(__file__).parents[1] / "library"
"""Content every game has."""


def _claim(noun: str, name: str, taken: Iterable[str]) -> None:
    if name in taken:
        raise ValueError(f"{noun} {name!r} is already registered")


class Game:
    """One game: its settings, its content, and everything registered for it."""

    def __init__(self, name: str, title: str, content: Path, settings: Settings) -> None:
        self.name = name
        self.title = title
        self.settings = settings
        self.roots = (Root(LIBRARY, readonly=True), Root(content))
        self.log = logging.getLogger(f"inkwold.{name}")
        self.types = ContentTypes(ENGINE_TYPES)
        self.rules = RuleBook()
        self.components = ComponentTypes()
        self.vocabulary = Vocabulary()
        self.parser = Parser(self.vocabulary)
        self.events: dict[str, type[Event]] = {}
        self.narrators: dict[type[Event], Narrator] = {}
        self.systems: list[tuple[str, int, int, System]] = []
        self.jobs: dict[str, Job] = {}
        self.guards: dict[Guarded, list[Guard]] = {a: [] for a in get_args(Guarded.__value__)}
        self.cautions: list[Caution] = []
        self.almanac: list[Remark] = []
        self.panels: dict[str, Panel] = {}
        self.mechanics: dict[str, Mechanic] = {}
        self.newcomers: list[Welcome] = []
        self.farewells: list[Farewell] = []
        self.settlers: list[Settler] = []
        self.first_answerers: list[Answer] = []
        self.answerers: list[Answer] = []
        self.describers: list[Describer] = []
        self.witnesses: list[Witness] = []
        self.offers: list[Offers] = []
        self.takers: list[Taker] = []
        self.money: Money | None = None
        self.mail_at = ""
        self.shortcuts: list[tuple[str, str]] = []
        self.gauges: dict[str, Gauge] = {}
        self.lenders: list[Lender] = []
        self.tasks: dict[str, tuple[TaskStep, TaskStep | None]] = {}
        self._reactions = Reactions()
        self._install_engine()

    @property
    def content_root(self) -> Path:
        return self.roots[-1].path

    def _install_engine(self) -> None:
        from engine.play import install
        from engine.server import building
        from engine.server import commands as session_commands

        for name, component in ENGINE_COMPONENTS.items():
            self.components.add(name, component)
        for event in ENGINE_EVENTS:
            self.add_event(event, ENGINE_NARRATORS.get(event))
        for slot in ENGINE_SLOTS:
            self.vocabulary.add_slot(slot)
        install(self)
        # Session commands never touch the simulation, but the parser must know them so that
        # help, completion and suggestions are the same everywhere, including on replay.
        session_commands.install(self)
        building.install(self)

    # --- Extension points ---------------------------------------------------------------------

    def add_content_type(self, content_type: ContentType) -> None:
        """Add a kind of definition. It gets files, validation, commands and a form."""
        self.types.add(content_type)

    def add_component(self, name: str, component: type[Component]) -> None:
        """Add live state that is saved with entities."""
        self.components.add(name, component)

    def add_event(self, event: type[Event], narrator: Narrator | None = None) -> None:
        """Add something that can happen, and optionally how it reads."""
        _claim("event", event.kind, self.events)
        self.events[event.kind] = event
        self.rules.events[event.kind] = event
        if narrator:
            self.narrators[event] = narrator

    def add_condition(self, name: str, condition: type[Condition]) -> None:
        """Add something content can ask about, under the name it is written with."""
        self.rules.add_condition(name, condition)

    def add_effect(self, name: str, effect: type[Effect]) -> None:
        """Add something content can make happen, under the name it is written with."""
        self.rules.add_effect(name, effect)

    def add_command(self, command: Command) -> None:
        """Teach the parser a command made with ``@command``."""
        for form in command.forms:
            first = form.partition(" ")[0]
            if first and first in {v.split()[0] for v in (command.name, *command.verbs)}:
                raise ValueError(
                    f"command {command.name!r}: leave out {first!r} from the form {form!r}. Forms "
                    "say what comes after the verb, and an empty one means the verb alone"
                )
        self.vocabulary.add(command)

    def also_say(self, name: str, *verbs: str) -> None:
        """Let players use more words for a command there is, such as *flee* for *back*."""
        self.vocabulary.also(name, *verbs)

    def add_slot(self, slot: Slot) -> None:
        """Add a kind of thing commands can ask for."""
        self.vocabulary.add_slot(slot)

    def add_system(self, name: str, run: System, every: int = 1, offset: int = 0) -> None:
        """Run ``run(world)`` every so many ticks. Systems run in the order added."""
        self.systems.append((name, max(1, every), offset, run))

    def add_job(self, name: str, run: Job) -> None:
        """Name a function that ``world.schedule`` can call later."""
        _claim("job", name, self.jobs)
        self.jobs[name] = run

    def on(self, event: type[Event], handler: Handler) -> None:
        """React to an event type and its subclasses, after it has been shown."""
        self._reactions.add(event, handler)

    def add_guard(self, action: Guarded, guard: Guard) -> None:
        """Forbid an action by returning a reason."""
        self.guards[action].append(guard)

    def add_caution(self, caution: Caution) -> None:
        """Stop players who are walking somewhere by name before a step they may regret.

        They can still take it themselves. To forbid a step, add a guard.
        """
        self.cautions.append(caution)

    def add_almanac(self, entry: Remark) -> None:
        """Add a sentence to what ``time`` says."""
        self.almanac.append(entry)

    def add_panel(self, panel: Panel) -> None:
        """Add standing information every client shows."""
        self.panels[panel.id] = panel

    def add_shortcut(self, label: str, command: str) -> None:
        """Put a button for a command at the top of the screen, such as one that opens a sheet."""
        self.shortcuts.append((label, command))

    def add_offers(self, offers: Offers) -> None:
        """Put buttons beside people and things: ``(world, viewer, target) -> commands``.

        Each is the name of a command that takes the target, such as *water*.
        """
        self.offers.append(offers)

    def add_gauge(self, gauge: Gauge) -> None:
        """Give characters something to spend and get back, such as breath."""
        _claim("gauge", gauge.name, self.gauges)
        self.gauges[gauge.name] = gauge

    def add_lender(self, lender: Lender) -> None:
        """Add to characters' numbers: ``(world, who, number) -> how much``, or 0."""
        self.lenders.append(lender)

    def add_task(self, name: str, done: TaskStep, broken: TaskStep | None = None) -> None:
        """Name work that takes time, and what happens when it is done or broken off."""
        _claim("task", name, self.tasks)
        self.tasks[name] = (done, broken)

    def allow_wearing(self, worn: Iterable[str], held: Iterable[str] = ()) -> None:
        """Let characters wear things in places such as *head*, and hold others in *hands*.

        Items then say where they go with ``wear``, and players get *wear* and *remove*.
        """
        from engine.play import wearing

        self.rules.places.update(dict.fromkeys(worn, False) | dict.fromkeys(held, True))
        wearing.install(self)

    def allow_groups(self, *kinds: GroupKind) -> None:
        """Let players band together: ``allow_groups(GroupKind("crew"))``.

        Each kind gets commands that begin with its name, such as *crew invite Ada*.
        """
        from engine.play import groups

        groups.install(self, kinds)

    def use_money(self, money: Money) -> None:
        """Say what people pay each other with, so that it can be sent, traded and paid as rent."""
        self.money = money

    def allow_mail(self, at: str = "") -> None:
        """Let players write to each other and send parcels, whether or not the other is awake.

        ``at`` is the tag of rooms where parcels are sent and collected. Without it, that can be
        done anywhere. Letters can be written and read wherever someone is.
        """
        from engine.play import mail

        self.mail_at = at
        mail.install(self)

    def allow_trades(self) -> None:
        """Let two players exchange things, once both have agreed to what is on each side."""
        from engine.play import trades

        trades.install(self)

    def allow_property(self) -> None:
        """Let players have rooms, chests and stalls of their own, made as ``property``.

        They are sent what they kept there when the rent runs out, so call ``allow_mail`` first.
        """
        from engine.play import property

        property.install(self)

    def allow_factions(self) -> None:
        """Let players please, cross and join factions, made as ``faction``."""
        from engine.play import factions

        factions.install(self)

    def allow_errands(self) -> None:
        """Let people have small jobs that never run out, made with the content type ``errand``."""
        from engine.play import errands

        errands.install(self)

    def add_goal[E: Event](
        self,
        name: str,
        says: str,
        about: Literal["npc", "item", "room"],
        event: type[E],
        counts: Callable[[World, E], Iterable[tuple[str, str, int]]],
    ) -> None:
        """Let errands ask for something this game counts, such as fish caught.

        ``says`` is what there is to do, such as *Catch {what}.* ``counts`` turns an event into
        ``(player id, content id, how many)`` for everyone it counts for.
        """
        self.rules.add_goal(Goal(name, says, (about,), event, counts))

    def add_taker(self, taker: Taker) -> None:
        """Decide what comes of giving something to an NPC. True means it has been dealt with."""
        self.takers.append(taker)

    def add_urgent(self, urgent: Urgent) -> None:
        """Say what someone may need to type in a hurry. It gets buttons of its own, and
        while it fits, Tab offers nothing else."""
        self.parser.urgent.append(urgent)

    def add_mechanic(self, name: str, summary: str) -> None:
        """Name a rule of play. The tests then insist that a help topic explains it."""
        self.mechanics[name] = Mechanic(name, summary)

    def on_newcomer(self, welcome: Welcome) -> None:
        """Set up a player who has just been created."""
        self.newcomers.append(welcome)

    def on_farewell(self, farewell: Farewell) -> None:
        """Settle what a player leaves behind when they delete a character.

        The character, all they carry and every mention of their id go by themselves. The last
        added runs first.
        """
        self.farewells.append(farewell)

    def on_content(self, settle: Settler) -> None:
        """Run whenever the world starts or its content changes, before anything else."""
        self.settlers.append(settle)

    def add_answerer(self, answer: Answer, first: bool = False) -> None:
        """Let NPCs answer *ask about* questions their dialogue does not cover.

        With ``first`` it is asked before their dialogue is, and may answer in its place.
        """
        (self.first_answerers if first else self.answerers).append(answer)

    def add_witness(self, witness: Witness) -> None:
        """Say what someone who saw an event believes happened, or None to leave it to others.

        Without one, NPCs remember who did what to what, for every event that is ``memorable``.
        """
        self.witnesses.append(witness)

    def add_describer(self, describe: Describer) -> None:
        """Add a sentence when ``(world, viewer, target)`` is looked at."""
        self.describers.append(describe)

    # --- Checking -----------------------------------------------------------------------------

    def first_room_fault(self, content: ContentSet) -> list[Problem]:
        """Whether new players would have somewhere to stand."""
        return checks.first_room(self, content)

    def faults(self, content: ContentSet) -> list[Problem]:
        """Ways the Python half and the content half of the game do not fit together."""
        return [
            *checks.first_room(self, content),
            *checks.level_panel(self),
            *checks.unexplained(self, content),
            *checks.unknown_mechanics(self, content),
        ]

    # --- Used by the engine -------------------------------------------------------------------

    def handlers(self, event: type[Event]) -> tuple[Handler, ...]:
        """Everything that reacts to an event, the most general first."""
        return self._reactions.to(event)

    def narrate(
        self, world: World, event: Event, viewers: Iterable[Entity]
    ) -> Iterator[tuple[Entity, Line]]:
        """What each viewer reads. Onlookers who would read the same thing share one line."""
        narrator = self.narrators.get(type(event))
        if narrator is None:
            return
        shared: tuple[Line | None, set[str]] | None = None
        for viewer in viewers:
            if shared and viewer.id not in shared[1]:
                line = shared[0]
            else:
                view = View(world, viewer)
                line = narrator(event, view)
                if not view.personal and viewer.id not in view.mentioned:
                    shared = line, view.mentioned
            if line is not None:
                yield viewer, line

    def refusal(
        self, action: Guarded, world: World, actor: Entity, thing: Entity | None, way: str = ""
    ) -> str | None:
        """Why some guard forbids an action, or None if none does."""
        for guard in self.guards[action]:
            reason = guard(world, actor, thing, way)
            if reason:
                return reason
        return None
