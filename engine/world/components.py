"""Live state the engine keeps on entities. None of it assumes a genre."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.world.entity import Component, Scalar


@dataclass(slots=True)
class Presence(Component):
    """A player's connection to the world."""

    online: bool = False
    since: int = 0
    """The tick they last connected or left."""
    first_seen: int = 0
    """The tick they were created."""


@dataclass(slots=True)
class Authority(Component):
    """What a player may do beyond playing: ``admin``, ``builder:*`` or ``builder:<area>``."""

    grants: list[str] = field(default_factory=list)
    muted_until: int = 0

    @property
    def admin(self) -> bool:
        return "admin" in self.grants

    def builds(self, area: str | None = None) -> bool:
        if self.admin or "builder:*" in self.grants:
            return True
        if area is None:
            return any(g.startswith("builder:") for g in self.grants)
        return f"builder:{area}" in self.grants


@dataclass(slots=True)
class Choice:
    """A numbered answer to a question the game asked, and the command it stands for."""

    label: str
    command: str


@dataclass(slots=True)
class Attention(Component):
    """What a player's next words may refer to."""

    question: str = ""
    choices: list[Choice] = field(default_factory=list)
    last: dict[str, str] = field(default_factory=dict)
    """Pronoun to entity id."""


@dataclass(slots=True)
class Conversation(Component):
    """An open dialogue with an NPC."""

    partner: str = ""
    """The id of the NPC, or empty when not talking."""
    node: str = ""
    """Where in the dialogue they are, or empty once the NPC has taken their leave."""
    since: int = 0
    """The tick something was last said in it."""


@dataclass(slots=True)
class Explored(Component):
    """Rooms a player has been in, in the order found, and who they last saw where."""

    rooms: dict[str, int] = field(default_factory=dict)
    """Room id to the tick it was first entered."""
    people: dict[str, str] = field(default_factory=dict)
    """NPC id to the id of the room they were last seen in."""
    came_from: str = ""
    """The id of the room before this one."""


@dataclass(slots=True)
class Following(Component):
    """Going wherever someone else goes."""

    leader: str = ""


@dataclass(slots=True)
class QuestState:
    stage: str
    since: int
    ending: str = ""


@dataclass(slots=True)
class Journal(Component):
    """A player's quests, and which once-only triggers they have already set off."""

    quests: dict[str, QuestState] = field(default_factory=dict)
    """Quest id to the stage reached."""
    fired: dict[str, int] = field(default_factory=dict)
    """Trigger to the tick it was set off."""


@dataclass(slots=True)
class Trip(Component):
    """Walking somewhere more than one room away."""

    goal: str = ""
    """The id of the room they are going to."""
    next_step: int = 0
    """The tick they take their next step."""
    doing: str = ""
    """What others see them doing on the way."""
    held: int = 0
    """How many ticks an NPC has put off going, for the sake of someone they are talking to."""


@dataclass(slots=True)
class Drives(Component):
    """How pressing each of an NPC's needs is, 0 to 100."""

    levels: dict[str, float] = field(default_factory=dict)
    """Need to how pressing it is."""
    pursuing: str = ""
    """The need they are seeing to now, if any."""
    habit: str = ""
    """What they were last seen doing, so that they don't do it again at once."""


@dataclass(slots=True)
class Bonds(Component):
    """How an entity feels about others, -100 to 100, where it differs from the definition."""

    regard: dict[str, int] = field(default_factory=dict)
    """Entity id to how much they like it."""


@dataclass(slots=True)
class Claim:
    """Something an entity believes happened. It may be wrong."""

    id: str
    act: str
    """What was done. The game decides the names."""
    subject: str
    """The id of who did it."""
    object: str = ""
    """What it was done to: an entity, or a definition."""
    place: str = ""
    """The id of the room it happened in."""
    tick: int = 0
    """When it happened."""
    confidence: int = 100
    """How sure they are, 0 to 100."""
    source: str = ""
    """Who told them. Empty when they saw it themselves."""
    hops: int = 0
    """How many people it passed through."""
    root: str = ""
    """The first-hand claim this grew from."""

    @property
    def firsthand(self) -> bool:
        return self.hops == 0


@dataclass(slots=True)
class Memory(Component):
    """What an entity remembers, oldest first, bounded by the owner's capacity."""

    claims: dict[str, Claim] = field(default_factory=dict)
    """By the id of the claim."""


@dataclass(slots=True)
class Stocked(Component):
    """When each of a room's stock entries was last refilled."""

    filled: dict[str, int] = field(default_factory=dict)


@dataclass(slots=True)
class Issued(Component):
    """What someone last took of each thing that a room gives out one of to each person."""

    items: dict[str, str] = field(default_factory=dict)
    """Kind of item to the id of the one they took."""


@dataclass(slots=True)
class Settled(Component):
    """When a room was first seen to be short of each kind of creature it keeps."""

    short: dict[str, int] = field(default_factory=dict)
    """Kind to the tick it was missed, or -1 while there are enough."""


@dataclass(slots=True)
class Haunt(Component):
    """Where one of many keeps to: the room it was brought into."""

    room: str = ""


@dataclass(slots=True)
class Levels(Component):
    """How much is left in each gauge that isn't full."""

    now: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class Loan:
    """Something added to one of a character's numbers for a while."""

    number: str
    by: float
    until: int
    """The tick it runs out."""
    kind: str = ""
    """Of several of one kind, only the best counts."""


@dataclass(slots=True)
class Loans(Component):
    """What a character has been lent, by whatever warmed, fed or helped them."""

    lent: list[Loan] = field(default_factory=list)


@dataclass(slots=True)
class Wearing(Component):
    """What a character has on."""

    places: dict[str, str] = field(default_factory=dict)
    """Where on them to the id of the item. One item may be in several places."""


@dataclass(slots=True)
class Unique(Component):
    """What sets one item apart from others made from the same definition.

    A name of its own goes in the entity's ``name``.
    """

    lends: dict[str, float] = field(default_factory=dict)
    """What it adds to its wearer's numbers, besides what its definition does."""
    note: str = ""
    """A sentence for whoever looks at it."""
    worth: int = 0
    """How much more it is worth than another of its kind."""


@dataclass(slots=True)
class Task(Component):
    """Something a character is in the middle of doing."""

    name: str = ""
    began: int = 0
    """The tick they started."""
    ends: int = 0
    """The tick it will be done."""
    data: dict[str, Scalar] = field(default_factory=dict)
    """What it needs to know when it is done."""
    doing: str = ""
    """What others see them doing."""


ENGINE_COMPONENTS: dict[str, type[Component]] = {
    "presence": Presence,
    "authority": Authority,
    "attention": Attention,
    "conversation": Conversation,
    "explored": Explored,
    "following": Following,
    "journal": Journal,
    "trip": Trip,
    "drives": Drives,
    "bonds": Bonds,
    "memory": Memory,
    "stocked": Stocked,
    "issued": Issued,
    "settled": Settled,
    "haunt": Haunt,
    "levels": Levels,
    "loans": Loans,
    "wearing": Wearing,
    "unique": Unique,
    "task": Task,
}
