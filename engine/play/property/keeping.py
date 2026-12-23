"""What keeps a property to those it belongs to, and what happens when the rent runs out."""

from __future__ import annotations

from dataclasses import dataclass

from engine.play.groups.roll import group_of, is_awake
from engine.play.mail.box import send_letter
from engine.play.movement import relocate
from engine.play.property.deeds import (
    DAY,
    Deed,
    Property,
    belongings,
    days_left,
    deeds,
    held_by,
    is_let_in,
    places_of,
    properties,
    property_of,
)
from engine.play.view import View
from engine.text import Line
from engine.world.entity import Entity
from engine.world.events import Event
from engine.world.names import room_id
from engine.world.world import World

NOTICE = 5
"""A letter comes when this fraction of a term is left: a fifth."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PropertyChanged(Event):
    """Someone took a property for their own, or it is free again."""

    kind = "property_changed"
    name: str
    how: str
    """Either taken or freed."""


def narrate(event: PropertyChanged, view: View) -> Line | None:
    if event.how != "taken" or view.is_reader(event.actor):
        return None
    return view.line(event, f"{{actor take}} {event.name} for their own.")


def keep_out(world: World, who: Entity, room: Entity | None, way: str) -> str | None:
    """Turn back anyone who walks into a room that isn't theirs."""
    found = property_of(world, room) if who.kind == "player" else None
    if found is None:
        return None
    id, each = found
    deed = deeds(world).get(id)
    if is_let_in(world, deed, who):
        return None
    if deed:
        return f"{each.name} is {world.name(deed.owner)}'s, and you aren't a guest."
    return f"{each.name} is locked. It could be yours: see “home”."


def keep_hands_off(world: World, who: Entity, item: Entity | None, way: str) -> str | None:
    """Stop anyone taking things out of a chest that isn't theirs."""
    found = property_of(world, world.get(item.place)) if item else None
    if who.kind != "player" or found is None or is_let_in(world, deeds(world).get(found[0]), who):
        return None
    deed = deeds(world).get(found[0])
    return f"That is {world.name(deed.owner)}'s." if deed else "That isn't yours."


def keep_within(world: World, who: Entity, item: Entity | None, into: str) -> str | None:
    """Stop people leaving things in what isn't theirs, or more than it holds."""
    found = property_of(world, world.get(into) if into else world.where(who))
    if who.kind != "player" or found is None:
        return None
    id, each = found
    if not is_let_in(world, deeds(world).get(id), who):
        return f"{each.name} isn't yours to put things in."
    if len(belongings(world, each)) >= each.holds:
        return f"There is no room for more. {each.name} holds {each.holds} things."
    return None


def clear_out(world: World, who: Entity, each: Property) -> None:
    """Put someone outside a property."""
    outside = world.room(each.at)
    if outside and not is_awake(who):
        world.move(who, outside.id)
    elif outside:
        world.tell(who, f"You can't stay in {each.name}.", "notice")
        relocate(world, who, outside)


def vacate(world: World, id: str, words: str) -> None:
    """End someone's hold on a property, and send them what they kept there."""
    deed, each = deeds(world).pop(id, None), properties(world).get(id)
    owner = world.get(deed.owner) if deed else None
    if each is None:
        return
    things = belongings(world, each)
    if owner:
        send_letter(world, owner, each.name, words, things)
    for place in places_of(world, each):
        for who in world.inside(place.id):
            if who.kind == "player":
                clear_out(world, who, each)
    world.emit(
        PropertyChanged(
            actor=owner.id if owner else None, place=room_id(each.at), name=each.name, how="freed"
        )
    )


def pass_on(world: World, who: Entity) -> None:
    """Settle what someone owns before they are deleted.

    What they shared with a group goes to whoever leads it, or will. The rest is free again.
    """
    for id, deed in list(held_by(world, who).items()):
        heir = _heir(world, who, deed)
        if heir is None:
            vacate(world, id, "")
            continue
        deed.owner = heir.id
        if heir.id in deed.guests:
            deed.guests.remove(heir.id)
        name = properties(world)[id].name
        words = f"{world.name(who)} is gone, and {name} is in your name now."
        send_letter(world, heir, name, words)


def _heir(world: World, who: Entity, deed: Deed) -> Entity | None:
    group = group_of(world, who, deed.shared) if deed.shared else None
    return world.get(group.leader_without(who.id)) if group else None


def collect_rent(world: World) -> None:
    """Warn people whose term is nearly over, and free what nobody has paid for."""
    known = properties(world)
    for id, deed in list(deeds(world).items()):
        owner, each = world.get(deed.owner), known.get(id)
        if each is None or owner is None:
            deeds(world).pop(id)
        elif deed.until and world.tick >= deed.until:
            vacate(world, id, "What you paid for has run out. This is what you kept here.")
        elif deed.until and not deed.warned and _is_nearly_over(world, deed, each):
            deed.warned = True
            left = days_left(world, deed)
            days = f"{left} day{'s' * (left != 1)}"
            words = f"This is yours for {days} more. To keep it, come and say “home pay”."
            send_letter(world, owner, each.name, words)


def _is_nearly_over(world: World, deed: Deed, each: Property) -> bool:
    return deed.until - world.tick <= world.ticks(each.days * DAY) // NOTICE
