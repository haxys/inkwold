"""Deeds: the things people do that others talk about.

A deed is a verb the town has opinions on, such as *took* or *mended*. Deeds are authored
content; doing one emits an event that witnesses remember and memory salt records.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated

from pydantic import Field

from engine.api import (
    Claim,
    ContentType,
    Definition,
    Effect,
    Entity,
    Event,
    Game,
    Given,
    Item,
    ItemRef,
    Line,
    NpcRef,
    Ref,
    RoomRef,
    RuleContext,
    View,
    World,
    article,
    begin_claim,
    npc_id,
    room_id,
)

DeedRef = Annotated[str, Ref("deed")]


class DeedKind(Definition):
    """Something people do that is worth talking about."""

    say: str = Field(description="How it is told: '{who} took {what} from {where}'.")
    alone: str = Field(default="", description="How it is told when the thing is unknown.")
    weight: int = Field(
        ge=-50, le=50, description="How much believing it moves someone's regard for the doer."
    )
    worse: DeedRef | None = Field(default=None, description="What a retelling may turn it into.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Deed(Event):
    """Someone did something the town will have a view on."""

    kind = "deed"
    memorable = True
    act: str
    what: str = ""
    """An item definition, a person's entity id, or plain words."""


def tell(world: World, claim: Claim, viewer: Entity | None = None) -> str:
    """A claim in words, as it would be said aloud."""
    kind = world.content.find(DeedKind, claim.act)
    if kind is None:
        return "something happened"
    who = "you" if viewer and viewer.id == claim.subject else world.name(claim.subject)
    template = kind.say if claim.object or "{what}" not in kind.say else (kind.alone or kind.say)
    if world.get(claim.place) is None:
        template = re.sub(r" \w+ \{where\}", "", template)
    where = world.name(claim.place)
    said = template.format(who=who, what=thing(world, claim.object, viewer), where=where)
    return said.replace("you was", "you were").strip()


def thing(world: World, object: str, viewer: Entity | None = None) -> str:
    if not object:
        return "something"
    if viewer and object == viewer.id:
        return "you"
    item = world.content.find(Item, object)
    if item:
        return article(item.name)
    entity = world.get(object)
    return world.label(entity) if entity else object


def do(world: World, actor: Entity, act: str, what: str = "", place: Entity | None = None) -> None:
    """Carry out a deed where the actor is, or in a named place."""
    spot = place or world.where(actor)
    world.emit(Deed(actor=actor.id, act=act, what=what, place=spot.id if spot else None))


def witness(world: World, event: Event) -> Claim | None:
    """What someone who saw an event would say happened."""
    if isinstance(event, Deed) and event.actor:
        act, what = event.act, event.what
    elif isinstance(event, Given) and event.actor:
        item = world.get(event.item)
        act, what = "common.gave", (item.proto or "") if item else ""
        if world.content.find(DeedKind, act) is None:
            return None
    else:
        return None
    return begin_claim(world, act, event.actor, what, event.place or "")


class DoDeed(Effect):
    """The player, or an NPC, does something others will talk about."""

    act: DeedRef
    """What was done."""
    who: NpcRef | None = Field(default=None, description="Leave out for the player.")
    item: ItemRef | None = None
    """What it was done with."""
    person: NpcRef | None = None
    """Whom it was done to."""
    room: RoomRef | None = Field(default=None, description="Leave out for this room.")

    def apply(self, ctx: RuleContext) -> None:
        actor = ctx.world.get(npc_id(self.who)) if self.who else ctx.actor
        what = self.item or (npc_id(self.person) if self.person else "")
        place = ctx.world.get(room_id(self.room)) if self.room else ctx.here
        if actor:
            do(ctx.world, actor, self.act, what, place)


def _narrate(event: Deed, view: View) -> Line | None:
    if view.is_reader(event.actor):
        return None
    claim = Claim("", event.act, event.actor or "", event.what, event.place or "")
    said = tell(view.world, claim, view.viewer)
    return Line(event.kind, view.phrase(f"{said}."), "quiet", event.data())


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "deed",
            DeedKind,
            "deeds.yaml",
            "Something people do that others talk about.",
            'say: "{who} whistled at {where}"\nweight: -1\n',
            shared=True,
        )
    )
    game.add_event(Deed, _narrate)
    game.add_witness(witness)
    game.add_effect("deed", DoDeed)
