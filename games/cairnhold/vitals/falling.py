"""Harm, and what becomes of someone at the end of their Health."""

from __future__ import annotations

from engine.api import (
    Entity,
    Line,
    Room,
    View,
    World,
    companions,
    lend,
    level,
    most,
    number,
    relocate,
    room_for,
    room_id,
    shift,
)
from games.cairnhold.vitals.creatures import foe_of
from games.cairnhold.vitals.fights import CALM_AFTER, Bested, Fell, Fight, Hurt, in_arena
from games.cairnhold.vitals.gauges import EMBER, FULL, HEALTH, STAMINA

LAST_EMBER = 40

REFUGE = "refuge"
"""The tag of the room where the fallen wake."""
SORE, SORE_FOR = 15, 20
"""How much less Health someone has after being carried home, and for how many minutes."""


def hurt(world: World, who: Entity, harm: float, by: Entity) -> None:
    """Take health from someone, and see to it if that was the last of it."""
    if who.kind == "npc" and by.kind == "player":
        tally = who.need(Hurt).by
        tally[by.id] = tally.get(by.id, 0) + harm
    if shift(world, who, HEALTH, -harm) > 0:
        _rally(world, who)
        return
    if _ember_holds(world, who):
        return
    _announce(world, who, by)
    if who.kind == "npc":
        _die(world, who)
    else:
        _wake(world, who)


def _ember_holds(world: World, who: Entity) -> bool:
    """Let someone who has learned to spend Ember to stay on their feet."""
    if not number(world, who, "last_ember") or level(world, who, EMBER) < LAST_EMBER:
        return False
    shift(world, who, EMBER, -LAST_EMBER)
    shift(world, who, HEALTH, 30)
    world.tell(who, "You should have fallen. Every ember in you says otherwise.", "story")
    return True


def _announce(world: World, who: Entity, by: Entity) -> None:
    room = world.where(who)
    hands = _hands(world, who)
    world.emit(
        Fell(
            actor=who.id,
            by=by.id,
            place=room.id if room else None,
            what=who.proto or "",
            helped=tuple(hand.id for hand in hands) if who.kind == "npc" else (),
        )
    )


def _hands(world: World, who: Entity) -> list[Entity]:
    """Everyone here who struck someone, and whoever is in a party with them."""
    struck = [e for id in who.need(Hurt).by if (e := world.get(id)) and e.place == who.place]
    beside = [friend for one in struck for friend in companions(world, one)]
    return list(dict.fromkeys([*struck, *beside]))


def _rally(world: World, who: Entity) -> None:
    """Once in each fight, someone who has learned to can find more in themselves."""
    wind, fight = number(world, who, "second_wind"), who.need(Fight)
    if wind and not fight.rallied and level(world, who, HEALTH) < most(world, who, HEALTH) / 4:
        fight.rallied = True
        shift(world, who, HEALTH, wind)
        shift(world, who, STAMINA, wind * 2)
        world.tell(who, "You find your second wind.", "notice")


def _die(world: World, creature: Entity) -> None:
    """Share out what a creature leaves among everyone who had a hand in it."""
    room = world.where(creature)
    for hand in _hands(world, creature):
        if room:
            _reward(world, hand, creature, room)
    world.destroy(creature)
    if room:
        _stand_down(world, room)


def _reward(world: World, hand: Entity, creature: Entity, room: Entity) -> None:
    kinds, kind = hand.need(Bested).kinds, creature.proto or ""
    kinds[kind] = kinds.get(kind, 0) + 1
    foe = foe_of(world, creature)
    for spoil in foe.spoils if foe else ():
        if world.rng.randrange(100) < spoil.chance:
            _keep(world, hand, world.spawn(spoil.item, room.id))


def _stand_down(world: World, room: Entity) -> None:
    """A fight is over the moment nothing here is still in it."""
    against = {e.need(Fight).target for e in world.characters(room.id) if e.has(Fight)}
    for player in world.characters(room.id):
        fight = player.get(Fight)
        if player.kind == "player" and fight and player.id not in against:
            fight.hot = -CALM_AFTER


def _keep(world: World, who: Entity, item: Entity) -> None:
    """Hand someone their share, or leave it at their feet if they can't carry it."""
    if room_for(world, who, item):
        world.move(item, who.id)
        world.tell(who, f"You take {world.label(item)} from it.", "notice")
    else:
        world.tell(who, f"You can't carry {world.label(item)}, so it stays here.", "notice")


def _wake(world: World, who: Entity) -> None:
    """Nobody dies. In the arena you are helped out, and anywhere else you are found."""
    here, sporting = world.where(who), in_arena(world, who)
    who.drop(Fight)
    refuge = _beside(world, here) if sporting and here else _refuge(world)
    if refuge:
        relocate(world, who, refuge)
    share = 1.0 if sporting else 0.5
    shift(world, who, HEALTH, most(world, who, HEALTH) * share)
    shift(world, who, STAMINA, FULL)
    if not sporting:
        lend(world, who, HEALTH, -SORE, SORE_FOR, "sore")
    where = world.name(refuge) if refuge else "the dark"
    said = (
        "Hands under your arms, and you are out of the ring. Someone tips water over your head. "
        "You have lost nothing but the bout."
        if sporting
        else f"Then nothing. Then warmth. Somebody found you, and you are in {where}, with "
        "everything you had. You will ache for a while."
    )
    world.tell(who, said, "story")


def _refuge(world: World) -> Entity | None:
    rooms = world.content.all(Room)
    ref = next((ref for ref, room in rooms.items() if REFUGE in room.tags), None)
    return world.room(ref or world.game.settings.start_room)


def _beside(world: World, room: Entity) -> Entity | None:
    place = world.place(room)
    ways = [world.get(room_id(exit.to)) for exit in place.exits.values()] if place else []
    return next((way for way in ways if way), None) or _refuge(world)


def narrate(event: Fell, view: View) -> Line:
    fallen = view.world.get(event.actor)
    if fallen and fallen.kind == "npc":
        return view.line(event, "{actor fall}, and it is over.", "action")
    return view.line(event, "{actor go} down.", "warning")
