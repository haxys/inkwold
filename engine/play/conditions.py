"""The conditions every game's builders can use."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Literal

from pydantic import Field

from engine.content.contentset import ContentSet
from engine.content.definitions import ClockTime, Quest, minutes
from engine.content.rules import Condition, Conditions, RuleContext
from engine.content.types import ItemRef, NpcRef, QuestRef, RoomRef
from engine.play.carrying import carried
from engine.play.minds import regard
from engine.play.numbers import number
from engine.world.components import Explored, Journal, QuestState
from engine.world.entity import Entity, Scalar
from engine.world.names import room_id

if TYPE_CHECKING:
    from engine.game import Game


Holder = Literal["actor", "here", "this", "world"]


def holder(ctx: RuleContext, on: Holder) -> Entity | None:
    if on == "world":
        return ctx.world.state
    found: Entity | None = getattr(ctx, on)
    return found


def speaker(ctx: RuleContext, npc: str | None) -> Entity | None:
    """The NPC that a rule names, or whoever it belongs to if it names nobody."""
    return ctx.world.npc(npc) if npc else ctx.this


def no_such_stage(content: ContentSet, ref: str, stage: str) -> Iterator[str]:
    """What is wrong with naming a stage that a quest doesn't have."""
    quest = content.find(Quest, ref)
    if quest and stage not in quest.stages:
        yield f"quest {ref} has no stage {stage!r}: {', '.join(quest.stages)}"


def _progress(ctx: RuleContext, quest: str) -> QuestState | None:
    """How far the player has got with a quest, if they have begun it."""
    journal = ctx.actor.get(Journal) if ctx.actor else None
    return journal.quests.get(quest) if journal else None


CONDITIONS: dict[str, type[Condition]] = {}


def _condition[C: Condition](name: str) -> Callable[[type[C]], type[C]]:
    def keep(cls: type[C]) -> type[C]:
        CONDITIONS[name] = cls
        return cls

    return keep


@_condition("flag")
class Flag(Condition):
    """A flag is set. With 'is' or 'at_least', its value is compared."""

    name: str
    """The flag, a word of your choosing."""
    on: Holder = "actor"
    """Whose flag: the actor's, this place's, this thing's, or the whole world's."""
    equals: Scalar | None = Field(default=None, alias="is")
    """The value it must have."""
    at_least: int | None = None
    """The number it must have reached."""

    def test(self, ctx: RuleContext) -> bool:
        owner = holder(ctx, self.on)
        value = owner.vars.get(self.name) if owner else None
        if self.at_least is not None:
            return isinstance(value, (int, float)) and value >= self.at_least
        return value == self.equals if self.equals is not None else bool(value)


@_condition("not")
class Not(Condition):
    """None of the listed conditions hold."""

    of: Conditions

    def test(self, ctx: RuleContext) -> bool:
        return not any(c.test(ctx) for c in self.of)


@_condition("any")
class AnyOf(Condition):
    """At least one of the listed conditions holds."""

    of: Conditions

    def test(self, ctx: RuleContext) -> bool:
        return any(c.test(ctx) for c in self.of)


@_condition("has")
class Has(Condition):
    """The player carries an item, or several."""

    item: ItemRef
    count: int = Field(default=1, ge=1)

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and len(carried(ctx.world, ctx.actor, self.item)) >= self.count


@_condition("has_tagged")
class HasTagged(Condition):
    """The player carries something with a tag."""

    tag: str
    count: int = Field(default=1, ge=1)

    def test(self, ctx: RuleContext) -> bool:
        if ctx.actor is None:
            return False
        held = (ctx.world.item(i) for i in ctx.world.items(ctx.actor.id))
        return sum(1 for item in held if item and self.tag in item.tags) >= self.count


@_condition("at")
class At(Condition):
    """The player is in a room."""

    room: RoomRef

    def test(self, ctx: RuleContext) -> bool:
        return ctx.here is not None and ctx.here.proto == self.room


@_condition("visited")
class Visited(Condition):
    """The player has been in a room."""

    room: RoomRef

    def test(self, ctx: RuleContext) -> bool:
        explored = ctx.actor.get(Explored) if ctx.actor else None
        return explored is not None and room_id(self.room) in explored.rooms


@_condition("present")
class Present(Condition):
    """An NPC is in the same room."""

    npc: NpcRef

    def test(self, ctx: RuleContext) -> bool:
        return ctx.here is not None and any(
            e.kind == "npc" and e.proto == self.npc for e in ctx.world.inside(ctx.here.id)
        )


@_condition("contains")
class Contains(Condition):
    """An item lies in this room."""

    item: ItemRef

    def test(self, ctx: RuleContext) -> bool:
        return ctx.here is not None and any(
            i.proto == self.item for i in ctx.world.items(ctx.here.id)
        )


@_condition("time")
class Time(Condition):
    """The clock is between two times. A span may run past midnight."""

    after: ClockTime
    """From this time, as 'HH:MM'."""
    before: ClockTime
    """Until this time. Earlier than 'after' means the next morning."""

    def test(self, ctx: RuleContext) -> bool:
        now, start, end = ctx.world.minute_of_day, minutes(self.after), minutes(self.before)
        return start <= now < end if start <= end else now >= start or now < end


@_condition("chance")
class Chance(Condition):
    """True this percent of the time."""

    percent: int = Field(ge=0, le=100)
    """How often it holds, out of 100."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.world.rng.randrange(100) < self.percent


@_condition("quest")
class QuestAt(Condition):
    """A quest has begun. With 'stage' or 'ending', it is exactly there."""

    quest: QuestRef
    stage: str = ""
    """The stage they must be in. Left out, any stage will do."""
    ending: str = ""
    """The ending they must have reached. Left out, any will do."""

    def test(self, ctx: RuleContext) -> bool:
        state = _progress(ctx, self.quest)
        if state is None:
            return False
        if self.ending:
            return state.ending == self.ending
        return state.stage == self.stage if self.stage else True

    def faults(self, content: ContentSet) -> Iterator[str]:
        if self.stage:
            yield from no_such_stage(content, self.quest, self.stage)
        quest = content.find(Quest, self.quest)
        endings = [s.ending for s in quest.stages.values() if s.ending] if quest else []
        if quest and self.ending and self.ending not in endings:
            yield f"quest {self.quest} has no ending {self.ending!r}: {', '.join(endings)}"


@_condition("quest_done")
class QuestDone(Condition):
    """A quest has ended, whatever the outcome."""

    quest: QuestRef

    def test(self, ctx: RuleContext) -> bool:
        state = _progress(ctx, self.quest)
        return state is not None and bool(state.ending)


@_condition("regard")
class Regard(Condition):
    """An NPC feels at least this warmly about the player. Leave out 'npc' for this NPC."""

    at_least: int = Field(ge=-100, le=100)
    """From -100 to 100."""
    npc: NpcRef | None = None

    def test(self, ctx: RuleContext) -> bool:
        who = speaker(ctx, self.npc)
        return (
            who is not None
            and ctx.actor is not None
            and regard(ctx.world, who, ctx.actor) >= self.at_least
        )


@_condition("number")
class NumberIs(Condition):
    """One of the player's numbers, such as warmth, has reached an amount."""

    name: str
    """The number. What they wear and what they are lent add to it."""
    at_least: float
    """The least it may be."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.actor is not None and number(ctx.world, ctx.actor, self.name) >= self.at_least


@_condition("event")
class EventIs(Condition):
    """In a trigger, a field of the event has a value: 'verb' is 'pull', say."""

    field: str
    """A field of the event, such as 'receiver' or 'item'."""
    equals: str = Field(alias="is")
    """The value it must have."""

    def test(self, ctx: RuleContext) -> bool:
        value = str(getattr(ctx.event, self.field, ""))
        if value == self.equals:
            return True
        entity = ctx.world.get(value)
        return entity is not None and entity.proto == self.equals


def install(game: Game) -> None:
    for name, condition in CONDITIONS.items():
        game.add_condition(name, condition)
