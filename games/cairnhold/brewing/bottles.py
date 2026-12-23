"""What is in a bottle, and what it does to whoever has it."""

from __future__ import annotations

from dataclasses import dataclass, field

from engine.api import (
    Component,
    Entity,
    Refused,
    Turn,
    Unique,
    World,
    command,
    lend,
    lent_by,
    number,
    shift,
)
from games.cairnhold.afflictions import Coated, cure, poison
from games.cairnhold.brewing.definitions import Trait, reading, venomous
from games.cairnhold.vitals.gauges import HEALTH

POTION, VENOM = "craft.potion", "craft.venom"
DOSES = 4


@dataclass(slots=True)
class Brewed(Component):
    """What is in a bottle, and how strong each part is."""

    traits: dict[str, float] = field(default_factory=dict)


def bottle(world: World, strengths: dict[str, float], place: str) -> Entity:
    """A potion or a venom with these things in it."""
    traits = {ref: world.content.need(Trait, ref) for ref in strengths}
    venom = venomous(traits.values())
    item = world.spawn(VENOM if venom else POTION, place)
    best = max(strengths, key=lambda ref: (bool(traits[ref].harm) == venom, traits[ref].worth))
    item.name = f"{world.name(item)} of {traits[best].name}"
    item.put(Brewed(dict(strengths)))
    notes = [reading(traits[ref], power) for ref, power in strengths.items()]
    good = sum(t.worth * strengths[ref] for ref, t in traits.items() if bool(t.harm) == venom)
    item.put(Unique({}, " ".join(notes), round(good)))
    return item


@command(
    "drink",
    "{item:held}",
    help="Drink a potion.",
    verbs=["quaff", "swallow"],
    group="Fighting",
    details="It takes no time, even in a fight.",
)
def drink(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    brewed = item.get(Brewed)
    if brewed is None:
        raise Refused(f"You can't drink the {world.name(item)}.")
    if item.proto == VENOM:
        raise Refused("You know better than that. Coat a weapon with it.")
    turn.tell(f"You drink the {world.name(item)}.")
    world.destroy(item)
    for ref, power in brewed.traits.items():
        trait = world.content.find(Trait, ref)
        if trait:
            _take_effect(world, player, trait, power)


def _take_effect(world: World, who: Entity, trait: Trait, power: float) -> None:
    for gauge, by in trait.restores.items():
        shift(world, who, gauge, by * power)
        if gauge == HEALTH:
            cure(who)
    for name, by in trait.lends.items():
        lend(world, who, name, by * power, trait.minutes, kind=f"potion {trait.id}")
    if trait.harm:
        poison(world, who, who, max(1, round(trait.harm * power / 2)), trait.seconds)
    else:
        world.tell(who, reading(trait, power), "notice")


@command(
    "coat",
    "{item:held} with|in {venom:held}",
    help="Put venom on a weapon.",
    verbs=["envenom", "poison"],
    group="Fighting",
)
def coat(turn: Turn) -> None:
    world, player = turn.world, turn.player
    item, venom = turn.entity("item"), turn.entity("venom")
    brewed = venom.get(Brewed)
    if lent_by(world, item).get("power", 0) <= 0:
        raise Refused(f"There's no edge on the {world.name(item)} to hold it.")
    if brewed is None or venom.proto != VENOM:
        raise Refused(f"The {world.name(venom)} would only make it wet.")
    worse = 1 + number(world, player, "venom") / 100
    harms = [
        (t.harm * power * worse, t.seconds)
        for ref, power in brewed.traits.items()
        if (t := world.content.find(Trait, ref)) and t.harm
    ]
    harm, seconds = max(harms, key=lambda h: h[0] * h[1])
    doses = DOSES + int(number(world, player, "doses"))
    item.put(Coated(max(1, round(harm)), seconds, doses))
    turn.tell(f"You draw the {world.name(item)} through it. Enough for {doses} blows.")
    world.destroy(venom)
