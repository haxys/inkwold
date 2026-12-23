"""Making things: recipes, how well they come out, and honing them afterwards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import Field

from engine.api import (
    ContentType,
    Definition,
    Entity,
    Event,
    Game,
    Item,
    ItemRef,
    Line,
    Reader,
    Refused,
    Row,
    Section,
    Span,
    Turn,
    View,
    World,
    begin_task,
    carried,
    choice_slot,
    command,
    link,
    listing,
    number,
    show_sheet,
    text,
)
from games.cairnhold.skills.definitions import Perk, PerkRef, Skill, SkillRef, has_perk, skill_of
from games.cairnhold.skills.growing import practise
from games.cairnhold.wrought import GRADES, LUCK, Made, refresh, stats, stats_of

SMITHING = "craft.smithing"
STATIONS = {
    "forge": "a forge",
    "bench": "a workbench",
    "still": "a still",
    "binding": "a binding table",
}
"""Room tags that make it possible to work there."""


class Recipe(Definition):
    """How to make something."""

    makes: ItemRef
    """What comes of it."""
    count: int = Field(default=1, ge=1, le=20)
    """How many of it."""
    station: Literal["forge", "bench", "still", "binding"]
    """The tag of the rooms it can be made in. “bench” is a workbench, “binding” a
    binding table."""
    needs: dict[ItemRef, int]
    """What it uses up, and how many of each."""
    skill: SkillRef = SMITHING
    """The skill it takes, and teaches."""
    at: int = Field(default=1, ge=1, le=100)
    """How good someone must be to try."""
    perk: PerkRef | None = None
    """A perk they must have too, if any."""
    seconds: int = Field(default=4, ge=1, le=60)
    """How long one takes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Crafted(Event):
    """Someone made something. ``proto`` is its kind and ``grade`` how it came out."""

    kind = "crafted"
    memorable = True
    item: str
    proto: str
    grade: str = ""
    count: int = 1


# --- Making -----------------------------------------------------------------------------------


def at_station(world: World, who: Entity, station: str) -> bool:
    """Whether someone is where this kind of work can be done."""
    here = world.where(who)
    place = world.place(here) if here else None
    return place is not None and station in place.tags


def need_station(world: World, who: Entity, station: str) -> None:
    """Stop here, and say so, if someone isn't where this kind of work can be done."""
    if not at_station(world, who, station):
        raise Refused(f"You need {STATIONS.get(station, station)} for that.")


def _amount(world: World, ref: str, count: int) -> str:
    kind = world.content.need(Item, ref)
    return f"{count} {kind.plural_name}" if count != 1 else f"1 {kind.name}"


def lacking(world: World, who: Entity, needs: dict[str, int]) -> list[str]:
    """What someone still needs, in words."""
    short = {ref: n - len(carried(world, who, ref)) for ref, n in needs.items()}
    return [_amount(world, ref, n) for ref, n in short.items() if n > 0]


def _barred(world: World, who: Entity, recipe: Recipe) -> str:
    """What someone would have to learn first."""
    if skill_of(who, recipe.skill) < recipe.at:
        return f"It takes {world.content.need(Skill, recipe.skill).name} {recipe.at}."
    if recipe.perk and not has_perk(who, recipe.perk):
        return f"It takes {world.content.need(Perk, recipe.perk).name}."
    return ""


def _why_not(world: World, who: Entity, recipe: Recipe) -> str:
    """Why someone can't make something now, wherever they are, or an empty string."""
    if reason := _barred(world, who, recipe):
        return reason
    if short := lacking(world, who, recipe.needs):
        return f"You still need {listing(short)}."
    return ""


@command(
    "make",
    "{number:number} {recipe:recipe}",
    "{recipe:recipe}",
    help="Make something from what you have. “Recipes” lists what there is.",
    verbs=["craft", "forge", "smith", "build me", "smelt", "sew"],
    group="Making",
    details="You need to be somewhere with the right tools. The further your skill is past what "
    "it takes, the better it comes out. Give a number to make several.",
)
def make(turn: Turn) -> None:
    world, player, ref = turn.world, turn.player, turn.text("recipe")
    recipe = world.content.need(Recipe, ref)
    need_station(world, player, recipe.station)
    if reason := _why_not(world, player, recipe):
        raise Refused(reason)
    left = max(1, min(50, turn.number("number"))) if turn.has("number") else 1
    name = world.content.need(Item, recipe.makes).name
    turn.tell(f"You start on the {name}.")
    _start(world, player, ref, recipe, left)


def _start(world: World, who: Entity, ref: str, recipe: Recipe, left: int) -> None:
    name = world.content.need(Item, recipe.makes).name
    begin_task(
        world, who, "make", recipe.seconds, {"recipe": ref, "left": left}, f"making a {name}"
    )


def _make(world: World, who: Entity, data: dict[str, Any]) -> None:
    ref = str(data["recipe"])
    recipe = world.content.find(Recipe, ref)
    if recipe is None or not at_station(world, who, recipe.station):
        return
    if reason := _why_not(world, who, recipe):
        world.tell(who, reason, "quiet")
        return
    for need, count in recipe.needs.items():
        for item in carried(world, who, need)[:count]:
            world.destroy(item)
    made = [_one(world, who, recipe) for _ in range(recipe.count)]
    grade = made[0].get(Made)
    world.emit(
        Crafted(
            actor=who.id,
            place=who.place,
            item=made[0].id,
            proto=recipe.makes,
            grade=GRADES[grade.grade].word if grade else "",
            count=len(made),
        )
    )
    worth = world.content.need(Item, recipe.makes).worth * len(made)
    practise(world, who, recipe.skill, 3 + recipe.at / 5 + worth / 12)
    left = int(data["left"]) - 1
    if left > 0 and not lacking(world, who, recipe.needs):
        _start(world, who, ref, recipe, left)


def _one(world: World, who: Entity, recipe: Recipe) -> Entity:
    item = world.spawn(recipe.makes, who.id)
    if world.content.need(Item, recipe.makes).wear:
        _finish(world, who, item, recipe)
    return item


def _finish(world: World, who: Entity, item: Entity, recipe: Recipe) -> None:
    """Decide how well something came out, and leave the maker's name on it."""
    past = skill_of(who, recipe.skill) - recipe.at + number(world, who, "craft")
    past += world.rng.uniform(-LUCK, LUCK)
    grade = max(i for i, g in enumerate(GRADES) if past >= g.above)
    item.put(Made(grade=grade, maker=world.name(who)))
    refresh(world, item)


@command(
    "hone",
    "{item:held}",
    help="Make a weapon or armour better, once, at a forge.",
    verbs=["sharpen", "temper", "improve", "upgrade"],
    group="Making",
    details="It uses one of whatever the thing is mostly made of. The better your Smithing, the "
    "more it does.",
)
def hone(turn: Turn) -> None:
    world, player, item = turn.world, turn.player, turn.entity("item")
    recipe = next((r for r in world.content.all(Recipe).values() if r.makes == item.proto), None)
    if recipe is None or recipe.station not in ("forge", "bench"):
        raise Refused(f"There's nothing to be done for the {world.name(item)}.")
    need_station(world, player, recipe.station)
    made = item.need(Made)
    if made.honed:
        raise Refused("That is as good as it will get.")
    stuff = next(iter(recipe.needs))
    if short := lacking(world, player, {stuff: 1}):
        raise Refused(f"You need {short[0]} to do it with.")
    world.destroy(carried(world, player, stuff)[0])
    skill = skill_of(player, recipe.skill)
    made.honed = round((8 + skill / 5) * (1 + number(world, player, "hone") / 100), 1)
    refresh(world, item)
    practise(world, player, recipe.skill, 5)
    turn.tell(f"You work over the {world.name(item)}. {stats(world, item).capitalize()} now.")


@command(
    "recipes",
    help="See what you can make, what it takes, and where.",
    verbs=["making", "recipe", "crafting"],
    group="Making",
)
def recipes(turn: Turn) -> None:
    world, player = turn.world, turn.player
    listed = sorted(world.content.all(Recipe).items(), key=lambda r: (r[1].at, r[0]))
    here = {station for station in STATIONS if at_station(world, player, station)}

    def section(title: str, note: str, some: list[tuple[str, Recipe]]) -> Section:
        rows = (_recipe_row(world, player, recipe, recipe.station in here) for _, recipe in some)
        return Section(title, tuple(rows), note)

    now = [r for r in listed if r[1].station in here and not _why_not(world, player, r[1])]
    sections = [section("You could make now", "", now)] if now else []
    for station in sorted(STATIONS, key=lambda s: s not in here):
        if there := [r for r in listed if r[1].station == station]:
            note = "Here." if station in here else ""
            sections.append(section(f"At {STATIONS[station]}", note, there))
    show_sheet(world, player, "Things to make", sections, "recipes")


def _recipe_row(world: World, who: Entity, recipe: Recipe, here: bool) -> Row:
    kind = world.content.need(Item, recipe.makes)
    needs = listing([_amount(world, need, n) for need, n in recipe.needs.items()])
    what = f" ({stats_of(kind.lends)})" if kind.lends else ""
    reason = _why_not(world, who, recipe)
    spans: list[Span] = [text(f"{needs}{what}. ")]
    spans.append(link("Make it", f"make {kind.name}") if here and not reason else text(reason))
    return Row(kind.name.capitalize(), tuple(spans))


def _crafted(event: Crafted, view: View) -> Line:
    item = view.world.get(event.item)
    if event.count > 1 and item:
        words = f"{{actor make}} {_amount(view.world, event.proto, event.count)}."
        return view.line(event, words, "action")
    return view.line(event, "{actor make} {a item}.", "action", item=event.item)


def _choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    found: dict[str, tuple[str, ...]] = {}
    for ref, recipe in reader.world.content.all(Recipe).items():
        kind = reader.world.content.find(Item, recipe.makes)
        if kind:
            found[ref] = (kind.name, kind.plural_name)
    return found


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "recipe",
            Recipe,
            "recipes.yaml",
            "How to make something.",
            "makes: {item}\nstation: bench\nneeds: {{item}: 1}\n",
        )
    )
    game.add_event(Crafted, _crafted)
    game.add_task("make", _make)
    game.add_slot(
        choice_slot(
            "recipe", "something to make", _choices, "Nobody has shown you how to make “{}”."
        )
    )
    for each in (make, hone, recipes):
        game.add_command(each)
    game.add_shortcut("Making", "recipes")
    game.add_mechanic("making", "Things can be made, and come out better in better hands.")
