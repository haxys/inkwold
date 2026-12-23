"""Binding: putting Ember into things, so that they lend more than they were made to."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import Field

from engine.api import (
    Component,
    ContentType,
    Definition,
    Entity,
    Game,
    Item,
    ItemRef,
    Reader,
    Refused,
    Row,
    Section,
    Turn,
    World,
    article,
    carried,
    choice_slot,
    command,
    listing,
    number,
    show_sheet,
    text,
)
from games.cairnhold.making import at_station, need_station
from games.cairnhold.skills.growing import practise
from games.cairnhold.wrought import Boon, Made, reading, refresh

BINDING = "craft.binding"


class Shard(Definition):
    """Something with loose Ember in it, for binding with."""

    item: ItemRef
    """What it is."""
    strength: float = Field(ge=0.1, le=3)
    """How strong a binding it makes in ordinary hands. 1 is a boon's full strength."""


@dataclass(slots=True)
class Boons(Component):
    """What someone has learned to bind."""

    known: list[str] = field(default_factory=list)


def boons_in(world: World, item: Entity) -> list[str]:
    """What is bound into an item, by someone or from the start."""
    made = item.get(Made)
    own = list(made.bound) if made else []
    kinds = world.content.all(Boon).items()
    return own + [ref for ref, boon in kinds if item.proto in boon.found_on and ref not in own]


def _power(world: World, who: Entity) -> float:
    return (60 + number(world, who, "binding")) / 100


@command(
    "unmake",
    "{item:held}",
    help="Take apart something with Ember bound in it, to learn how it was done.",
    verbs=["disenchant", "unbind"],
    group="Making",
    details="The thing is gone for good.",
)
def unmake(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    need_station(world, player, "binding")
    found, known = boons_in(world, item), player.need(Boons).known
    if not found:
        raise Refused(f"There's nothing bound into the {world.name(item)}.")
    if world.is_worn(item):
        raise Refused("Take it off first.")
    turn.tell(f"The {world.name(item)} comes apart in your hands, and the warmth goes out of it.")
    learned = [ref for ref in found if ref not in known]
    for ref in found:
        name = world.content.need(Boon, ref).name
        if ref in learned:
            known.append(ref)
            turn.tell(f"You see how it was done. You can bind things of {name} now.", "notice")
        else:
            turn.tell(f"You already know how to bind things of {name}.", "quiet")
    world.destroy(item)
    shard = _weakest(world) if number(world, player, "clean_break") else None
    if shard:
        left = world.spawn(shard.item, player.id)
        turn.tell(f"You are left holding a {world.name(left)}.")
    practise(world, player, BINDING, 12 if learned else 5)


def _weakest(world: World) -> Shard | None:
    return min(world.content.all(Shard).values(), key=lambda shard: shard.strength, default=None)


@command(
    "bind",
    "{boon:boon} into|to|in {item:held}",
    "{boon:boon} into|to|in {item:held} with {shard:held}",
    help="Put Ember from a shard into something you wear or wield.",
    verbs=["enchant"],
    group="Making",
    details="Learn what to bind by unmaking things that have it. The strongest shard you carry "
    "is used unless you say which.",
)
def bind(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    ref = turn.text("boon")
    boon = world.content.need(Boon, ref)
    need_station(world, player, "binding")
    if ref not in player.need(Boons).known:
        raise Refused("You have yet to learn how. Unmake something that has it.")
    _check_room(world, player, item, ref, boon)
    shard, strength = _shard(turn)
    strength = round(strength * _power(world, player), 2)
    world.destroy(shard)
    item.need(Made).bound[ref] = strength
    refresh(world, item)
    turn.tell(
        f"It takes. You have {article(world.name(item))}. {reading(boon, strength)}", "notice"
    )
    practise(world, player, BINDING, 10 + strength * 5)


def _check_room(world: World, who: Entity, item: Entity, ref: str, boon: Boon) -> None:
    """Stop here, and say so, if a boon won't go into a thing."""
    kind, there = world.item(item), boons_in(world, item)
    if kind is None or not set(kind.wear) & set(boon.into):
        raise Refused(f"It won't take. That goes into things for the {listing(boon.into, 'or')}.")
    if ref in there:
        raise Refused(f"The {world.name(item)} has that in it already.")
    if len(there) >= 1 + number(world, who, "bindings"):
        raise Refused(f"There's no room for more in the {world.name(item)}.")


def _shard(turn: Turn) -> tuple[Entity, float]:
    world, shards = turn.world, turn.world.content.all(Shard).values()
    if turn.has("shard"):
        item = turn.entity("shard")
        found = next((s for s in shards if s.item == item.proto), None)
        if found is None:
            raise Refused(f"There's no loose Ember in the {world.name(item)}.")
        return item, found.strength
    for shard in sorted(shards, key=lambda s: -s.strength):
        if held := carried(world, turn.player, shard.item):
            return held[0], shard.strength
    raise Refused("You need a shard with some Ember in it.")


def _best_held(world: World, who: Entity) -> Shard | None:
    held = [s for s in world.content.all(Shard).values() if carried(world, who, s.item)]
    return max(held, key=lambda s: s.strength, default=None)


@command(
    "boons",
    help="See what you can bind into things.",
    verbs=["bindings", "enchantments"],
    group="Making",
)
def boons(turn: Turn) -> None:
    world, player = turn.world, turn.player
    # Without a shard, show what the weakest would do, so that nothing falls short of its promise.
    shard = _best_held(world, player) or _weakest(world)
    strength = _power(world, player) * (shard.strength if shard else 1)
    known = [world.content.find(Boon, ref) for ref in player.need(Boons).known]
    rows = [
        Row(
            f"Of {boon.name}",
            (text(f"{reading(boon, strength)} For the {listing(boon.into, 'or')}."),),
        )
        for boon in known
        if boon
    ]
    note = "" if rows else "Nothing yet. Unmake something with Ember in it to learn how it is done."
    if rows and shard:
        using = article(world.content.need(Item, shard.item).name)
        note = f"This is what you would get with {using}. A stronger shard does more."
    sections = [Section("You can bind", tuple(rows), note)]
    held = [item for item in world.items(player.id) if boons_in(world, item)]
    if more := tuple(Row("", (text(world.name(item)),)) for item in held):
        sections.append(Section("You carry, with Ember in them", more))
    show_sheet(world, player, "Boons", sections, "boons")


def _choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {ref: (b.name, f"of {b.name}") for ref, b in reader.world.content.all(Boon).items()}


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    """Say what an item that came with a boon does. One bound later says so in its note."""
    if thing.kind != "item":
        return ""
    found = any(thing.proto in boon.found_on for boon in world.content.all(Boon).values())
    return "There is Ember bound in it." if found else ""


def _offers(world: World, viewer: Entity, thing: Entity) -> list[str]:
    if thing.place != viewer.id or world.is_worn(thing) or thing.kind != "item":
        return []
    return ["unmake"] if at_station(world, viewer, "binding") and boons_in(world, thing) else []


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "boon",
            Boon,
            "boons.yaml",
            "Something that can be bound into a thing.",
            "name: patience\nsummary: 'It lends you {n} Stamina.'\nlends: {stamina: 10}\n"
            "into: [body]\n",
            shared=True,
        )
    )
    game.add_content_type(
        ContentType(
            "shard",
            Shard,
            "shards.yaml",
            "Something with loose Ember in it.",
            "item: {item}\nstrength: 0.5\n",
        )
    )
    game.add_component("boons", Boons)
    game.add_slot(choice_slot("boon", "something to bind", _choices, "Nobody binds “{}”."))
    for each in (unmake, bind, boons):
        game.add_command(each)
    game.add_describer(_look)
    game.add_offers(_offers)
    game.add_mechanic("binding", "Ember can be bound into things, once unmaking has taught you.")
