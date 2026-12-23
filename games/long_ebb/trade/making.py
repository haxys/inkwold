"""Work: turning some goods into others, by townsfolk or for a wage."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from engine.api import Component, Entity, Event, Line, Turn, View, World, command, listing, passes
from games.long_ebb.trade.definitions import Recipe, Shop
from games.long_ebb.trade.purse import pay
from games.long_ebb.trade.stock import counted, name_of, put, shelf, shop_in


@dataclass(slots=True)
class Works(Component):
    """When each recipe last ran, and what is holding it up."""

    last: dict[str, int] = field(default_factory=dict)
    stuck: dict[str, str] = field(default_factory=dict)
    shifts: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class Worked(Event):
    """A batch of something was finished."""

    kind = "worked"
    recipe: str


def lack(world: World, recipe: Recipe) -> str:
    """Why a batch cannot be made now, or an empty string."""
    stock = shelf(world, recipe.shop)
    short = [item for item, need in recipe.uses.items() if stock.get(item, 0) < need]
    if short:
        return "no " + listing((name_of(world, i) for i in short), "or")
    if not passes(recipe.when, world.context(None, _place(world, recipe))):
        return recipe.lack or "the conditions are wrong"
    return ""


def _place(world: World, recipe: Recipe) -> Entity | None:
    shop = world.content.find(Shop, recipe.shop)
    return world.room(shop.room) if shop else None


def make(world: World, recipe: Recipe) -> None:
    for item, count in recipe.uses.items():
        put(world, recipe.shop, item, -count)
    for item, count in recipe.makes.items():
        put(world, recipe.shop, item, count)


def produce(world: World) -> None:
    """Have everyone who is at their work, and is due to, make a batch or say what stops them."""
    works = world.part(Works)
    for ref, recipe in world.content.all(Recipe).items():
        place = _place(world, recipe)
        worker = world.npc(recipe.worker) if recipe.worker else None
        if place is None or (recipe.worker and (worker is None or worker.place != place.id)):
            continue
        if ref in works.last and world.minutes_since(works.last[ref]) < recipe.every:
            continue
        works.stuck.pop(ref, None)
        if _glutted(world, recipe):
            continue
        if reason := lack(world, recipe):
            works.stuck[ref] = reason
            continue
        works.last[ref] = world.tick
        make(world, recipe)
        world.emit(Worked(actor=worker.id if worker else None, place=place.id, recipe=ref))


def _glutted(world: World, recipe: Recipe) -> bool:
    shop, stock = world.content.find(Shop, recipe.shop), shelf(world, recipe.shop)
    wares = shop.wares if shop else {}
    return all(
        item in wares and stock.get(item, 0) >= 2 * wares[item].usual for item in recipe.makes
    )


@command(
    "work",
    help="Do a shift where you are, for a wage.",
    verbs=["do a shift", "help out", "labour", "labor"],
    group="Trade",
    details="Your work makes real goods from what is on the shelf there. If something is "
    "missing there is nothing to work with, and you will be told what.",
)
def work(turn: Turn) -> None:
    world, player = turn.world, turn.player
    found = shop_in(world, turn.here)
    jobs = [
        (ref, recipe)
        for ref, recipe in world.content.all(Recipe).items()
        if found and recipe.shop == found[0] and recipe.wage
    ]
    if not jobs:
        turn.tell("There's no paid work here.")
        return
    reasons = []
    for ref, recipe in jobs:
        if reason := _idle(world, player, ref, recipe):
            reasons.append(f"{recipe.title}: {reason}")
            continue
        world.part(Works).shifts[_shift(player, ref)] = world.tick
        make(world, recipe)
        pay(player, recipe.wage)
        world.emit(Worked(actor=player.id, place=turn.here.id, recipe=ref))
        turn.tell(f"You earn {recipe.wage} tallies.", "notice")
        return
    turn.tell("Not just now. " + "; ".join(reasons).capitalize() + ".")


def _shift(player: Entity, recipe: str) -> str:
    return f"{player.id}|{recipe}"


def _idle(world: World, player: Entity, ref: str, recipe: Recipe) -> str:
    """Why someone can't do a batch for a wage now, or an empty string."""
    last = world.part(Works).shifts.get(_shift(player, ref))
    rest = recipe.every - world.minutes_since(last) if last is not None else 0
    if rest > 0:
        return f"you need {rest} minutes' rest from it"
    return lack(world, recipe) or ("there's enough already" if _glutted(world, recipe) else "")


def narrate_work(event: Worked, view: View) -> Line | None:
    recipe = view.world.content.find(Recipe, event.recipe)
    if recipe is None or not event.actor:
        return None
    goods = listing(counted(view.world, item, count) for item, count in recipe.makes.items())
    return view.line(event, f"{{actor finish}} {recipe.title}: {goods}.", "quiet")


def holdups(world: World, item: str) -> Iterator[str]:
    """Why an item is short, followed back through what it is made from."""
    seen, queue = {item}, [item]
    while queue:
        current = queue.pop(0)
        for ref, recipe in world.content.all(Recipe).items():
            reason = world.part(Works).stuck.get(ref) if current in recipe.makes else None
            if reason:
                yield f"{recipe.title} has stopped: {reason}"
                fresh = [i for i in recipe.uses if i not in seen]
                seen.update(fresh)
                queue += fresh
