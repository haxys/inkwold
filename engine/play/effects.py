"""The effects every game's builders can use."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.definitions import Item
from engine.content.rules import Conditions, Effect, Effects, RuleContext, passes, run
from engine.content.types import ItemRef, NpcRef, QuestRef, RoomRef
from engine.play.carrying import carried
from engine.play.conditions import Holder, holder, no_such_stage, speaker
from engine.play.minds import shift_regard
from engine.play.movement import relocate
from engine.play.numbers import lend
from engine.play.prose import fill
from engine.play.quests import advance, begin
from engine.play.trips import set_out
from engine.world import events as ev
from engine.world.components import Presence
from engine.world.entity import Scalar
from engine.world.names import npc_id, room_id
from engine.world.world import World

if TYPE_CHECKING:
    from engine.game import Game


EFFECTS: dict[str, type[Effect]] = {}


def _effect[E: Effect](name: str) -> Callable[[type[E]], type[E]]:
    def keep(cls: type[E]) -> type[E]:
        EFFECTS[name] = cls
        return cls

    return keep


@_effect("tell")
class Tell(Effect):
    """Show text to the player. '{name}' becomes their name."""

    text: str
    tone: Literal["plain", "quiet", "story", "notice", "warning"] = "plain"

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            ctx.world.tell(ctx.actor, fill(ctx, self.text), self.tone)


@_effect("announce")
class Announce(Effect):
    """Show text to everyone here, or everyone everywhere."""

    text: str
    everywhere: bool = False
    """Tell the whole world, not only this place."""
    tone: Literal["plain", "quiet", "story", "notice", "warning"] = "story"

    def worldwide(self) -> bool:
        return self.everywhere

    def apply(self, ctx: RuleContext) -> None:
        place = None if self.everywhere else (ctx.here.id if ctx.here else "")
        ctx.world.emit(ev.Announced(words=fill(ctx, self.text), place=place, tone=self.tone))


@_effect("say")
class Say(Effect):
    """An NPC speaks aloud. Leave out 'npc' for this NPC."""

    text: str
    npc: NpcRef | None = None

    def apply(self, ctx: RuleContext) -> None:
        who = speaker(ctx, self.npc)
        if who and who.place:
            ctx.world.emit(ev.Said(actor=who.id, place=who.place, words=fill(ctx, self.text)))


@_effect("emote")
class Emote(Effect):
    """An NPC does something visible. The text follows their name."""

    text: str
    npc: NpcRef | None = None

    def apply(self, ctx: RuleContext) -> None:
        who = speaker(ctx, self.npc)
        if who and who.place:
            ctx.world.emit(ev.Emoted(actor=who.id, place=who.place, words=fill(ctx, self.text)))


@_effect("set")
class Set(Effect):
    """Set a flag on the player, this thing, the room or the world. 'to: false' clears it."""

    name: str
    """The flag, a word of your choosing."""
    to: Scalar = True
    """The value to give it. false clears it."""
    on: Holder = "actor"
    """Whose flag: the actor's, this place's, this thing's, or the whole world's."""

    def worldwide(self) -> bool:
        return self.on == "world"

    def apply(self, ctx: RuleContext) -> None:
        owner = holder(ctx, self.on)
        if owner:
            ctx.world.set_var(owner, self.name, self.to)


@_effect("add")
class Add(Effect):
    """Add to a number kept in a flag."""

    name: str
    """The flag to count with."""
    by: int = 1
    """How much to add. Below 0 takes away."""
    on: Holder = "actor"
    """Whose flag: the actor's, this place's, this thing's, or the whole world's."""

    def worldwide(self) -> bool:
        return self.on == "world"

    def apply(self, ctx: RuleContext) -> None:
        owner = holder(ctx, self.on)
        if owner:
            old = owner.vars.get(self.name, 0)
            total = (old if isinstance(old, (int, float)) else 0) + self.by
            ctx.world.set_var(owner, self.name, total)


@_effect("give")
class Give(Effect):
    """Put a new item in the player's hands."""

    item: ItemRef
    count: int = Field(default=1, ge=1, le=50)

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor and ctx.world.content.find(Item, self.item):
            for _ in range(self.count):
                item = ctx.world.spawn(self.item, ctx.actor.id)
            tail = f" (×{self.count})" if self.count > 1 else ""
            ctx.world.tell(ctx.actor, f"You now have {ctx.world.label(item)}{tail}.", "notice")


@_effect("take")
class Take(Effect):
    """Remove an item the player carries."""

    item: ItemRef
    count: int = Field(default=1, ge=1, le=50)

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            for item in carried(ctx.world, ctx.actor, self.item)[: self.count]:
                ctx.world.destroy(item)


@_effect("place")
class Place(Effect):
    """Put a new item in this room, or another."""

    item: ItemRef
    room: RoomRef | None = None

    def apply(self, ctx: RuleContext) -> None:
        room = ctx.world.room(self.room) if self.room else ctx.here
        if room and ctx.world.content.find(Item, self.item):
            ctx.world.spawn(self.item, room.id)


@_effect("vanish")
class Vanish(Effect):
    """Remove this item from the world."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.this and ctx.this.kind == "item":
            ctx.world.destroy(ctx.this)


@_effect("move")
class Move(Effect):
    """Take the player to a room."""

    room: RoomRef

    def apply(self, ctx: RuleContext) -> None:
        room = ctx.world.room(self.room)
        if ctx.actor and room:
            relocate(ctx.world, ctx.actor, room)


@_effect("send")
class Send(Effect):
    """An NPC walks to a room, then returns to their routine."""

    npc: NpcRef
    room: RoomRef

    def apply(self, ctx: RuleContext) -> None:
        npc = ctx.world.get(npc_id(self.npc))
        if npc:
            set_out(ctx.world, npc, room_id(self.room), "")


@_effect("lend")
class Lend(Effect):
    """Add to one of the player's numbers for a while."""

    number: str
    """The number to add to."""
    by: float
    """How much. Below 0 takes away."""
    minutes: int = Field(ge=1, le=10_000)
    """How long it lasts."""
    kind: str = ""
    """What sort of help it is. Of several of one sort, only the best counts."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            lend(ctx.world, ctx.actor, self.number, self.by, self.minutes, self.kind)


@_effect("begin")
class Begin(Effect):
    """Start a quest, if the player has not already."""

    quest: QuestRef

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            begin(ctx.world, ctx.actor, self.quest)


@_effect("advance")
class AdvanceTo(Effect):
    """Move a quest the player has begun to a stage."""

    quest: QuestRef
    stage: str
    """The stage to move them to."""

    def apply(self, ctx: RuleContext) -> None:
        if ctx.actor:
            advance(ctx.world, ctx.actor, self.quest, self.stage)

    def faults(self, content: ContentSet) -> Iterator[str]:
        yield from no_such_stage(content, self.quest, self.stage)


@_effect("warm")
class Warm(Effect):
    """An NPC thinks better of the player, or worse with a negative number."""

    by: int = Field(ge=-100, le=100)
    """How much, from -100 to 100."""
    npc: NpcRef | None = None

    def apply(self, ctx: RuleContext) -> None:
        who = speaker(ctx, self.npc)
        if who and ctx.actor:
            shift_regard(ctx.world, who, ctx.actor, self.by)


@_effect("after")
class After(Effect):
    """Run more effects once some minutes have passed."""

    minutes: int = Field(ge=1, le=10_000)
    """How many world minutes to wait."""
    do: Effects

    def apply(self, ctx: RuleContext) -> None:
        ctx.world.schedule(
            ctx.world.ticks(self.minutes),
            "effects",
            {
                "do": [effect.raw for effect in self.do],
                "actor": ctx.actor.id if ctx.actor else None,
                "this": ctx.this.id if ctx.this else None,
            },
        )


@_effect("if")
class If(Effect):
    """Run some effects when conditions hold, and optionally others when they do not."""

    when: Conditions
    then: Effects
    """What happens if they hold."""
    otherwise: Effects = Field(default=(), alias="else")
    """What happens if they don't."""

    def apply(self, ctx: RuleContext) -> None:
        run(self.then if passes(self.when, ctx) else self.otherwise, ctx)


def _run_later(world: World, data: dict[str, Any]) -> None:
    actor = world.get(data["actor"])
    presence = actor.get(Presence) if actor else None
    if actor and presence and not presence.online and actor.kind == "player":
        # Try again when they are back, so a disconnect never loses a story beat.
        world.schedule(world.ticks(10), "effects", data)
        return
    effects = world.game.rules.parse_effects(data["do"])
    run(effects, world.context(actor, world.get(data["this"])))


def install(game: Game) -> None:
    for name, effect in EFFECTS.items():
        game.add_effect(name, effect)
    game.add_job("effects", _run_later)
