"""The content types every game gets: areas, rooms, items, NPCs, dialogue, quests and help."""

from __future__ import annotations

import difflib
import re
from collections.abc import Iterable, Iterator
from functools import lru_cache
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import AfterValidator, BeforeValidator, Field

from engine.content.problems import Fault
from engine.content.rules import Conditions, Effects
from engine.content.types import (
    AreaRef,
    ContentType,
    Definition,
    DialogueRef,
    EventRef,
    ItemRef,
    NpcRef,
    Part,
    Prose,
    RoomRef,
)
from engine.text import pluralise

if TYPE_CHECKING:
    from engine.content.contentset import ContentSet

COMPASS: dict[str, tuple[int, int]] = {
    "north": (0, -1),
    "northeast": (1, -1),
    "east": (1, 0),
    "southeast": (1, 1),
    "south": (0, 1),
    "southwest": (-1, 1),
    "west": (-1, 0),
    "northwest": (-1, -1),
    "up": (0, 0),
    "down": (0, 0),
    "in": (0, 0),
    "out": (0, 0),
}
OPPOSITE = {
    "north": "south",
    "south": "north",
    "east": "west",
    "west": "east",
    "northeast": "southwest",
    "southwest": "northeast",
    "northwest": "southeast",
    "southeast": "northwest",
    "up": "down",
    "down": "up",
    "in": "out",
    "out": "in",
}


def _clock(value: Any) -> Any:
    if isinstance(value, int) and not isinstance(value, bool):
        # YAML 1.1 habits: an unquoted 6:30 may arrive as sexagesimal minutes.
        return f"{value // 60:02d}:{value % 60:02d}"
    return value


def _valid_clock(value: str) -> str:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", value)
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        raise ValueError("expected a time like 06:30")
    return f"{int(match[1]):02d}:{match[2]}"


ClockTime = Annotated[str, BeforeValidator(_clock), AfterValidator(_valid_clock)]
"""A time of day, as ``HH:MM``."""


@lru_cache(maxsize=1440)
def minutes(clock: str) -> int:
    """Minutes after midnight for 'HH:MM'."""
    hours, _, mins = clock.partition(":")
    return int(hours) * 60 + int(mins)


def read_time(said: str) -> int | None:
    """Minutes after midnight for a time somebody typed, or None if it isn't one."""
    try:
        return minutes(_valid_clock(said if len(said) == 5 else said.zfill(5)))
    except ValueError:
        return None


def _no_such(noun: str, name: str, known: Iterable[str]) -> str:
    near = difflib.get_close_matches(name, list(known), n=1)
    return f"there is no {noun} called {name!r}" + (f"; did you mean {near[0]!r}?" if near else "")


class Trigger(Part):
    """Run effects when something happens here, or to this."""

    on: EventRef = Field(description="The event to react to, such as 'moved' or 'taken'.")
    when: Conditions = ()
    do: Effects = ()
    once: bool = Field(default=False, description="Fire once per player, then never again.")


class Action(Part):
    """A verb this thing offers. It appears as a button and works when typed."""

    label: str = Field(default="", description="Button text. Defaults to the verb and the name.")
    aliases: tuple[str, ...] = Field(default=(), description="Other verbs that mean the same.")
    show: Conditions = Field(default=(), description="Offer the action only when these hold.")
    when: Conditions = Field(default=(), description="Needed for it to work.")
    do: Effects = ()
    otherwise: Effects = Field(default=(), description="Runs instead when 'when' does not hold.")


class Area(Definition):
    """A region of the world, and the scope builders are given permission for."""

    name: str
    """What players see it called."""
    summary: str = ""
    """A line about it, for builders."""
    order: int = Field(default=100, description="Where the area sorts in lists.")


class Exit(Part):
    """A way out of a room."""

    to: RoomRef
    """Where it leads."""
    when: Conditions = Field(default=(), description="Needed to pass.")
    blocked: str = Field(default="", description="What the player reads when they cannot pass.")
    hidden: Conditions = Field(default=(), description="Hide the exit while these hold.")
    label: str = Field(default="", description="A short phrase, such as 'a rusted hatch'.")


ExitField = Annotated[Exit, BeforeValidator(lambda v: {"to": v} if isinstance(v, str) else v)]


class Stock(Part):
    """Items a room keeps supplied."""

    item: ItemRef
    count: int = Field(default=1, ge=1, le=50)
    """How many to keep here."""
    every: int = Field(default=0, ge=0, description="Minutes between refills. 0 never refills.")
    always: bool = Field(
        default=False,
        description="Replace it the moment it is taken, so that everyone can have one.",
    )
    one_each: bool = Field(
        default=False,
        description="Only for someone who has none with them. Taking another brings back the last "
        "one they took, if it was left lying somewhere. Spares put down here are cleared away.",
    )
    put_back: Prose = Field(
        default=(), description="What whoever puts down a spare reads as it is cleared away."
    )


StockField = Annotated[Stock, BeforeValidator(lambda v: {"item": v} if isinstance(v, str) else v)]


class Resident(Part):
    """A kind of creature a room keeps some of."""

    npc: NpcRef = Field(description="Which kind. It needs 'many: true'.")
    count: int = Field(default=1, ge=1, le=20)
    """How many to keep here."""
    every: int = Field(
        default=60, ge=1, description="Minutes from when one is gone to when another comes."
    )


class Room(Definition):
    """A place."""

    name: str
    """The heading players see."""
    description: Prose
    """What it is like to stand here. Passages with conditions add to it."""
    exits: dict[str, ExitField] = Field(default_factory=dict)
    """The ways out, by direction or by a word such as 'hatch'."""
    details: dict[str, Prose] = Field(
        default_factory=dict,
        description="Things to look at. Commas separate names: 'bell, brass bell'.",
    )
    stock: tuple[StockField, ...] = ()
    """Things found here, and how often they come back."""
    residents: tuple[Resident, ...] = ()
    """Kinds of creature that live here, and how soon others take the place of any that are gone."""
    tags: tuple[str, ...] = ()
    triggers: tuple[Trigger, ...] = ()
    """Reactions to events in this room."""
    actions: dict[str, Action] = Field(default_factory=dict)
    """Extra things to do here, each offered as a button and as words to type."""
    at: tuple[int, int] | None = Field(default=None, description="Map position, east and south.")

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        for index, resident in enumerate(self.residents):
            npc = content.find(Npc, resident.npc)
            if npc and not npc.many:
                message = f"there is only one {resident.npc}; give it 'many: true' to keep it here"
                yield ("residents", index, "npc"), message


class Item(Definition):
    """Something that can be held, or that sits in a room."""

    name: str
    """As it reads mid-sentence, without 'a' or 'the': 'tin whistle'."""
    description: Prose
    """What 'look at' says."""
    nouns: tuple[str, ...] = Field(default=(), description="Other words players may use for it.")
    plural: str = ""
    """For several of them. Left out, it is worked out from the name."""
    fixed: bool = Field(default=False, description="Cannot be picked up.")
    container: bool = Field(default=False, description="Other items can be put inside.")
    bulk: int = Field(
        default=1,
        ge=0,
        le=100,
        description="How much it counts towards what someone can carry, in the game's own unit: "
        "pounds in both games here.",
    )
    capacity: int = Field(
        default=0,
        ge=0,
        le=500,
        description="How much more someone can carry while they have it, as with a bag. Only the "
        "best one counts, so two bags are no better than one.",
    )
    wear: Annotated[
        tuple[str, ...], BeforeValidator(lambda v: (v,) if isinstance(v, str) else v)
    ] = Field(
        default=(),
        description="Where it is worn or held to be used, such as 'body', in games where things "
        "can be. A list if it takes up several places.",
    )
    lends: dict[str, float] = Field(
        default_factory=dict,
        description="What it adds to its wearer's numbers while it is on: {warmth: 5}. The game "
        "decides what the numbers mean, except 'capacity', which is how much they can carry.",
    )
    worth: int = Field(
        default=0,
        ge=0,
        description="What it is worth, in games whose rules buy and sell by it. 0 is worthless.",
    )
    text: Prose = Field(default=(), description="What it says when read.")
    tags: tuple[str, ...] = ()
    visible: Conditions = ()
    """Only people for whom these hold can see it."""
    triggers: tuple[Trigger, ...] = ()
    """Reactions to events involving this thing."""
    actions: dict[str, Action] = Field(default_factory=dict)
    """Extra things to do with it, each offered as a button and as words to type."""

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        for place in self.wear:
            if place not in content.book.places:
                known = ", ".join(content.book.places) or "nothing is worn in this game"
                yield ("wear",), f"there is nowhere called {place!r} to wear it: {known}"

    @property
    def plural_name(self) -> str:
        """What several of them are called."""
        return self.plural or pluralise(self.name)


class RoutineStep(Part):
    """Where an NPC spends part of the day, and what they are seen doing."""

    start: ClockTime = Field(alias="from", description="When this part of the day begins.")
    at: RoomRef
    """Where to be from then on."""
    doing: str = Field(default="", description="Completes 'Mara is ...'.")
    asleep: bool = Field(
        default=False, description="They sleep through it, so they show none of their habits."
    )


class Habit(Part):
    """Something an NPC does now and then, for others to notice."""

    does: str
    """Completes 'Mara ...': 'counts nails under her breath'."""
    at: RoomRef | None = Field(default=None, description="The only place they do it, if any.")


HabitField = Annotated[Habit, BeforeValidator(lambda v: {"does": v} if isinstance(v, str) else v)]


class Need(Part):
    """A drive that grows until the NPC acts on it, whatever their routine says."""

    per_hour: int = Field(ge=0, le=100)
    """How fast it grows, out of 100."""
    urgent: int = Field(default=70, ge=1, le=100)
    """The level at which they drop everything and go."""
    go: RoomRef | None = Field(default=None, description="Where they go to satisfy it.")
    when: Conditions = Field(default=(), description="Needed for the visit to help.")
    do: Effects = Field(default=(), description="Runs when it is satisfied.")
    relief: int = Field(default=100, ge=1, le=100)
    """How much one visit takes off."""
    doing: str = Field(default="", description="What they are seen doing about it.")


class Npc(Definition):
    """A person or creature with a life of its own."""

    name: str
    """Their full name. Players can use any word of it."""
    short: str = Field(
        default="",
        description="What people call them when they talk about them, such as 'Dr. Pike'. Left "
        "out, it is the first word of the name.",
    )
    presence: str = Field(
        default="is here",
        description="Completes 'Mara ...' where the people in a place are listed. Someone who is "
        "only heard might be 'on the line' instead.",
    )
    description: Prose
    """What 'look at' says."""
    pronouns: Literal["they", "she", "he", "it"] = "they"
    plural: str = Field(default="", description="What several are called, if not just with an 's'.")
    nouns: tuple[str, ...] = ()
    """Other words for them, such as their trade."""
    role: str = Field(default="", description="A short tag shown beside the name.")
    home: RoomRef
    """Where they start, and go when nothing else calls."""
    many: bool = Field(
        default=False,
        description="A kind of creature and not one in particular. There are none until a room's "
        "'residents' or a rule brings them in, and each keeps to where it appeared.",
    )
    routine: tuple[RoutineStep, ...] = ()
    """Where they are at each time of day. The latest step that applies wins."""
    needs: dict[str, Need] = Field(default_factory=dict)
    """Drives that grow by the hour until they go and see to them."""
    bonds: dict[NpcRef, Annotated[int, Field(ge=-100, le=100)]] = Field(
        default_factory=dict, description="How they feel about others, -100 to 100."
    )
    traits: tuple[str, ...] = ()
    """Words that rules and other people's opinions can refer to."""
    dialogue: DialogueRef | None = None
    """What they say when talked to."""
    idle: tuple[HabitField, ...] = ()
    """Small habits others notice while they are awake."""
    parting: tuple[str, ...] = Field(
        default=(),
        description="What they might say when they have to go in the middle of a conversation. "
        "Left out, it is something anyone might say.",
    )
    carries: tuple[ItemRef, ...] = ()
    """What they have on them when they first appear."""
    visible: Conditions = ()
    """Only people for whom these hold can see them."""
    triggers: tuple[Trigger, ...] = ()
    """Reactions to events they are part of or witness."""
    actions: dict[str, Action] = Field(default_factory=dict)
    """Extra things to do with them, each offered as a button and as words to type."""


class Opening(Part):
    """Chooses which node a conversation starts at. The first that passes wins."""

    when: Conditions = ()
    go: str
    """The node to open with."""


class Option(Part):
    """Something the player can say."""

    text: str
    """What the player says."""
    acts: str = Field(
        default="",
        description="Completes 'Ada ...' when this is something done and not said: "
        "'hands over the box'.",
    )
    about: tuple[str, ...] = Field(
        default=(),
        description="Asking this person about any of these is the same as saying this, whenever "
        "it could be said.",
    )
    when: Conditions = ()
    do: Effects = ()
    """What choosing it causes."""
    go: str = Field(default="", description="The next node. Empty ends the conversation.")


class Node(Part):
    """One turn of an NPC's side of a conversation."""

    say: Prose = ()
    """What they say. Leave it out where 'do' tells the story."""
    do: Effects = ()
    """What happens as they say it."""
    options: tuple[Option, ...] = ()
    """The replies offered. With none, the conversation ends."""


class Topic(Part):
    """An answer to 'ask someone about something'."""

    words: tuple[str, ...]
    """Any of these brings it up."""
    when: Conditions = ()
    say: Prose
    """What they say about it."""
    do: Effects = ()


class Dialogue(Definition):
    """What an NPC says and what can be said back."""

    start: Annotated[
        tuple[Opening, ...], BeforeValidator(lambda v: [{"go": v}] if isinstance(v, str) else v)
    ]
    """Where a conversation opens. The first entry whose conditions hold is used."""
    nodes: dict[str, Node]
    """Everything they can say, by name."""
    topics: tuple[Topic, ...] = ()
    """Answers to 'ask them about' something."""
    unknown: str = Field(default="", description="Said when asked about something unfamiliar.")

    def faults(self) -> Iterator[Fault]:
        for index, opening in enumerate(self.start):
            if opening.go not in self.nodes:
                yield ("start", index, "go"), _no_such("node", opening.go, self.nodes)
        for name, node in self.nodes.items():
            for index, option in enumerate(node.options):
                if option.go and option.go not in self.nodes:
                    path = ("nodes", name, "options", index, "go")
                    yield path, _no_such("node", option.go, self.nodes)


class Advance(Part):
    """A way out of a quest stage."""

    when: Conditions
    to: str
    """The stage to move to."""
    do: Effects = ()


class Stage(Part):
    """One step of a quest."""

    journal: Prose = Field(description="What the player's journal says at this step.")
    hint: Prose = Field(
        default=(),
        description="A nudge, shown when the player asks for a hint. On an ending, it is what to "
        "do afterwards, and shows once nothing else is on the go.",
    )
    at: RoomRef | None = Field(
        default=None,
        description="Where to go for this step. The hint then adds which way that is.",
    )
    advance: tuple[Advance, ...] = ()
    """Ways on from here. The first whose conditions hold is taken."""
    do: Effects = Field(default=(), description="Runs on reaching this stage.")
    shared: bool = Field(
        default=False,
        description="Bring along any companions who are here and just as far. 'do' then runs for "
        "each of them. Leave it out where each should make their own choice.",
    )
    ending: str = Field(default="", description="Names the outcome. Marks the quest finished.")


class Quest(Definition):
    """A story with stages. The first stage listed is where it begins."""

    name: str
    """Its title in the journal."""
    summary: str
    """One line on what it is about."""
    lead: str = Field(
        default="",
        description="Where to find it. Offered as a hint to someone with nothing else to do.",
    )
    stages: dict[str, Stage] = Field(min_length=1)
    """The steps, by name. It begins at the first."""
    begin: Conditions = Field(default=(), description="Starts by itself when these hold.")
    tutorial: bool = False
    """Whether this teaches newcomers. Its hints are offered more readily."""

    def faults(self) -> Iterator[Fault]:
        for name, stage in self.stages.items():
            for index, advance in enumerate(stage.advance):
                if advance.to not in self.stages:
                    path = ("stages", name, "advance", index, "to")
                    yield path, _no_such("stage", advance.to, self.stages)
            if stage.ending and stage.advance:
                yield ("stages", name), "an ending cannot also advance; remove one of them"


class Help(Definition):
    """A help topic."""

    title: str
    """What the topic is called in lists."""
    body: str
    """The explanation. Leave a blank line between paragraphs."""
    keywords: tuple[str, ...] = ()
    """Other words people may search for."""
    mechanics: tuple[str, ...] = Field(
        default=(), description="Names of the registered mechanics this topic explains."
    )
    when: Conditions = Field(default=(), description="Suggest this topic when these hold.")


ENGINE_TYPES: tuple[ContentType, ...] = (
    ContentType("area", Area, "area.yaml", "A region of rooms.", "name: The Old Pier\n"),
    ContentType(
        "room",
        Room,
        "rooms.yaml",
        "A place players can stand in.",
        "name: Pier End\ndescription: Planks give way to open air.\n",
    ),
    ContentType(
        "item",
        Item,
        "items.yaml",
        "A thing to find, carry or use.",
        "name: tin whistle\ndescription: It has a dent where a thumb goes.\n",
        shared=True,
    ),
    ContentType(
        "npc",
        Npc,
        "npcs.yaml",
        "A character with a routine, needs and opinions.",
        "name: Old Perrin\ndescription: Mending a net by feel.\nhome: {room}\n",
    ),
    ContentType(
        "dialogue",
        Dialogue,
        "dialogue.yaml",
        "A conversation.",
        "start: hello\nnodes:\n  hello:\n    say: Mind the gap.\n",
    ),
    ContentType(
        "quest",
        Quest,
        "quests.yaml",
        "A story with stages and choices.",
        "name: A Small Favour\nsummary: Someone needs a hand.\n"
        "stages:\n  begin:\n    journal: Find out what they need.\n",
    ),
    ContentType(
        "help",
        Help,
        "help.yaml",
        "A help topic.",
        "title: Fishing\nbody: Stand by water and wait.\n",
    ),
)

__all__ = [
    "COMPASS",
    "ENGINE_TYPES",
    "OPPOSITE",
    "Action",
    "Advance",
    "Area",
    "AreaRef",
    "Dialogue",
    "Exit",
    "Help",
    "Item",
    "Need",
    "Node",
    "Npc",
    "Opening",
    "Option",
    "Quest",
    "Room",
    "RoutineStep",
    "Stage",
    "Stock",
    "Topic",
    "Trigger",
    "minutes",
]
