# Make a new game

A game is a Python package. It says what is special about its world and hands that to
the engine. The examples are in `games/`, and yours is a folder anywhere: see [Worlds of your own](worlds.md). The engine never imports a game, and a game imports nothing from the engine except
[`engine.api`](reference/api.md). A test enforces both.

This page makes a game called Hothouse, where plants dry out unless somebody waters them. To follow along, run
`inkwold init Hothouse`, empty its `content` folder, delete `rules.py` and `playthrough.txt`, and write these files in
their place. Wherever the folder is, its modules import each other as `games.hothouse`.
Every file is shown whole. The test suite builds the game from this page and plays it.

## What you get without writing any code

Rooms and maps, people with routines and needs, things to carry, conversation, quests, the
parser, saving, accounts, the browser and terminal clients, the creation tools and replay. If that is enough,
`__init__.py` is the only Python you need.

## 1. The package

```python file=hothouse/__init__.py
"""Hothouse: a glass room in winter."""

from pathlib import Path

from engine.api import Game, Settings
from games.hothouse import plants, winter

game = Game(
    "hothouse",
    "Hothouse",
    Path(__file__).parent / "content",
    Settings(
        start_room="house.glass",
        tagline="It is snowing. Not in here.",
        welcome="The door sticks, then gives, and the warm comes out at you.",
        opening_minute=8 * 60,
        theme={"level": "plants/Driest", "motif": "water"},
    ),
)
plants.install(game)
winter.install(game)
```

| Setting | Is |
| --- | --- |
| `start_room` | Where new players appear |
| `tagline`, `welcome` | Shown at the door, before someone gives a name |
| `opening_minute` | The time of day a new world starts at |
| `seconds_per_tick` | Real seconds between one step of the world and the next. People's moves are counted in steps |
| `ticks_per_minute` | Steps in a minute of the world's clock. One is usual, and makes a day of 24 real minutes. A game with fights reads better with more: Cairnhold has four |
| `capacity`, `capacity_unit` | How much a person can carry, and what it is counted in, such as `lb`. Items say theirs as `bulk` |
| `memory_capacity` | How many things an NPC remembers |
| `theme` | `level` names a panel gauge, or `panel/Row label`, that the client gives your style sheet as `--level`. `motif` is put on the page for it as `data-motif` |

## 2. The content

Content is YAML, in a folder for each area. The [builder guide](builder-guide.md) explains it all.

```yaml file=hothouse/content/house/area.yaml
house:
  name: The Glass House
```

```yaml file=hothouse/content/house/rooms.yaml
glass:
  name: The Glass House
  description:
    - Panes run with wet. Snow has made the roof white and the light soft.
    - when: {dry: house.fern}
      text: The fern has started to curl.
    - when: stove_lit
      text: An iron stove ticks in the corner.
  details:
    panes, roof: Wet, and cold to touch.
  exits: {out: house.yard}
  stock: [{item: house.fern}, {item: house.can}]
  actions:
    light:
      label: Light the stove
      show: {not: stove_lit}
      do: [{light_stove: {hours: 2}}]

yard:
  name: The Yard
  description: Snow to the knee, and one line of footprints. They are yours.
  exits: {in: house.glass}
```

```yaml file=hothouse/content/house/items.yaml
fern:
  name: tree fern
  description: Older than the building, and it leans on a pane as if it knows that.
  fixed: true
can:
  name: watering can
  description: Dented copper, with a long spout.
```

## 3. The rules

This one file adds a new kind of content, some live state, an event, a command, a condition, something
that happens as time passes, and a panel. Section 6 adds the rest. The [API reference](reference/api.md)
has every signature.

```python file=hothouse/plants.py
"""Plants drink. Somebody has to bring the water."""

from dataclasses import dataclass

from pydantic import Field

from engine.api import (
    Component,
    Condition,
    ContentType,
    Definition,
    Entity,
    Event,
    Game,
    ItemRef,
    Line,
    Panel,
    Row,
    RuleContext,
    Turn,
    View,
    World,
    carried,
    command,
    text,
)

DRY = 30.0


class Plant(Definition):
    """How thirsty one kind of thing is."""

    item: ItemRef
    """The thing that grows."""
    thirst: float = Field(gt=0, le=100)
    """How much of its water it uses in an hour, out of 100."""


@dataclass(slots=True)
class Soil(Component):
    """Live state. It is saved with whatever entity it is attached to."""

    water: float = 60.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Watered(Event):
    """An event is something that happened. Narrators say how it reads to each viewer."""

    kind = "watered"
    memorable = True
    plant: str


def narrate(event: Watered, view: View) -> Line:
    return view.line(event, "{actor water} {the plant}.", plant=event.plant)


def plants(world: World) -> list[tuple[Entity, Plant]]:
    kinds = {plant.item: plant for plant in world.content.all(Plant).values()}
    return [(e, kinds[e.proto]) for e in world.of_kind("item") if e.proto in kinds]


def drink(world: World) -> None:
    for entity, plant in plants(world):
        soil = entity.need(Soil)
        soil.water = max(0.0, soil.water - plant.thirst / 60)


@command(
    "water",
    "{plant:thing}",
    help="Water a plant.",
    group="Growing",
    details="You need the watering can.",
)
def water(turn: Turn) -> None:
    world, plant = turn.world, turn.entity("plant")
    if plant.id not in {entity.id for entity, _ in plants(world)}:
        turn.tell("That doesn't grow.")
    elif not carried(world, turn.player, "house.can"):
        turn.tell("You need something to water it with.")
    else:
        plant.need(Soil).water = 100.0
        world.emit(Watered(actor=turn.player.id, place=turn.here.id, plant=plant.id))


class Dry(Condition):
    """A plant of this kind is short of water."""

    item: ItemRef

    def test(self, ctx: RuleContext) -> bool:
        return any(
            entity.proto == self.item and entity.need(Soil).water < DRY
            for entity, _ in plants(ctx.world)
        )


def rows(world: World, player: Entity) -> list[Row]:
    levels = [entity.need(Soil).water for entity, _ in plants(world)]
    if not levels:
        return []
    driest = min(levels)
    return [Row("Driest", (text("Thirsty" if driest < DRY else "Content"),), driest / 100)]


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "plant", Plant, "plants.yaml", "Something that drinks.", "item: {item}\nthirst: 10\n"
        )
    )
    game.add_component("soil", Soil)
    game.add_event(Watered, narrate)
    game.add_command(water)
    game.add_condition("dry", Dry)
    game.add_system("drink", drink)
    game.add_panel(Panel("plants", "Plants", rows))
    game.add_mechanic("watering", "Plants dry out unless somebody waters them.")
```

```yaml file=hothouse/content/house/plants.yaml
fern:
  item: house.fern
  thirst: 30
```

A form is what follows the command's name, so leave the name out. `{plant:thing}` takes "water fern". For a
command that is typed alone, give no forms at all, and for one that can be either, add an empty one:
`@command("water", "", "{plant:thing}", …)`. A form that repeats the name is refused when the game loads.

In the narrator, `{actor water}` reads "You water" to the one who did it and "Ada waters" to everyone
else, and `{the plant}` becomes a name they can click.

`plant.need(Soil)` gives a plant its `Soil`, made with its defaults the first time. Panels, conditions and
narrators may use it too: while the world is only being looked at, a new one is lent and not kept.
`get` returns None instead.

`{plant:thing}` matches anything in sight, and that includes scenery from a room's `details`, which is not
an entity. `turn.entity` tells the player no and stops there, so the command need not check. The
[slots](reference/api.md#slots) are listed with what each one gives.

A command's own name wins over another word for one of the engine's. Were this one called `pick`, it would
be what "pick" does here, although the engine reads that as "take".

Because `Plant` is a schema, builders can already `build create plant house.moss`, fill in a form for it, and
be told when they get it wrong. The condition works anywhere conditions go: descriptions,
dialogue, quests, triggers.

## 4. The help

Each mechanic you register needs a topic that explains it. Copy the coverage tests in
`tests/test_docs.py` by adding your game's name to `GAMES` there, and they will hold you to it.

```yaml file=hothouse/content/house/help.yaml
watering:
  title: Watering
  keywords: [plants, dry, can]
  mechanics: [watering]
  body: >-
    Plants dry out by the hour. Pick up the can, then “water” one. Someone else can do it for you,
    and they will remember that they did.
stove:
  title: The stove
  keywords: [fire, light, warm]
  mechanics: [stove]
  body: >-
    “Light” the stove in the glass house. It burns for two hours. Without it, think twice about the yard.
```

## 5. Play it

`inkwold serve hothouse` opens it. Here is what the test types:

```session hothouse player
> look
Panes run with wet
> water fern
You need something to water it with
> take can
You take
> water fern
You water
> help watering
Plants dry out by the hour
> water can
That doesn't grow
> water panes
You can only look at the panes
> out
Snow to the knee
> drop can
The snow would have it
> in
> travel to yard
no fire to come back to
> light stove
The stove catches
> look
An iron stove ticks
```

## 6. The other kinds of rule

This is the second file, `winter.py`. It has something world-wide, an effect for content to use, a thing
that happens later, a guard and a caution.

```python file=hothouse/winter.py
"""The stove, and the snow it keeps out."""

from dataclasses import dataclass
from typing import Any

from pydantic import Field

from engine.api import (
    Announced,
    Component,
    Condition,
    Effect,
    Entity,
    Game,
    RuleContext,
    World,
    room_id,
)

YARD = room_id("house.yard")


@dataclass(slots=True)
class Stove(Component):
    """There is one stove, so this belongs to the world: ``world.part(Stove)``."""

    lit: bool = False


class StoveLit(Condition):
    """The stove is burning."""

    def test(self, ctx: RuleContext) -> bool:
        return ctx.world.part(Stove).lit


class LightStove(Effect):
    """Light the stove. It goes out by itself."""

    hours: int = Field(default=2, gt=0, le=12)
    """How long it burns."""

    def apply(self, ctx: RuleContext) -> None:
        world, room = ctx.world, ctx.here.id if ctx.here else None
        world.part(Stove).lit = True
        world.emit(Announced(place=room, words="The stove catches, and begins to tick."))
        world.schedule(world.ticks(self.hours * 60), "stove_out", {"room": room})


def stove_out(world: World, data: dict[str, Any]) -> None:
    """A job. Its data is plain, because it is saved until the time comes."""
    world.part(Stove).lit = False
    world.emit(Announced(place=data["room"], words="The stove burns out."))


def keep_hold(world: World, actor: Entity, thing: Entity | None, way: str) -> str | None:
    """A guard. A reason stops the action, whoever is doing it. None lets it go on."""
    return "The snow would have it in a minute." if actor.place == YARD else None


def cold_out(world: World, walker: Entity, destination: Entity, way: str) -> str | None:
    """A caution. It stops someone walking there by name, who can still take the step."""
    if destination.id == YARD and not world.part(Stove).lit:
        return "There is no fire to come back to."
    return None


def install(game: Game) -> None:
    game.add_component("stove", Stove)
    game.add_condition("stove_lit", StoveLit)
    game.add_effect("light_stove", LightStove)
    game.add_job("stove_out", stove_out)
    game.add_guard("drop", keep_hold)
    game.add_caution(cold_out)
    game.add_mechanic("stove", "A stove keeps the winter out for as long as it burns.")
```

`light_stove` and `stove_lit` are now words builders can use anywhere, with a form and a check on `hours`.
To react to something that happens, whoever did it, use `game.on(Event, handler)`.
The [list of events](reference/rules.md#events) says what there is.

### If characters have bodies

A game asks for these in `build`, and gets nothing it doesn't ask for:

- `game.add_gauge(Gauge("breath", "Breath", 20, recovers=2))` gives everyone something to spend. Read it with
  `level`, change it with `shift`, and show it with a row in a panel, which `pinned=True` keeps in sight above where players type.
- `game.allow_wearing(["head", "body"], held=["hands"])` adds *wear* and *remove*. An item says where it goes
  with `wear: body`, and what it adds with `lends: {warmth: 5}`.
- `number(world, who, "warmth")` adds up what they wear and what they have been lent. What a number means is up
  to your rules, except `capacity`, which is how much they can carry. `lend` adds to one for a while, and so
  does the effect of that name.
- `game.add_task("dig", done, broken)` names work that takes time. `begin_task` starts someone on it. Leaving
  the room or typing *stop* breaks it off.
- An NPC with `many: true` is a kind and not a person. A room keeps some with `residents`.
- `item.put(Unique({"warmth": 3}, "Someone has mended it well.", worth=12))` makes one item different from
  others of its kind. Give it a name of its own with `item.name`. `worth_of` and `lent_by` count both.

### If players need a page to themselves

`show_sheet(world, player, "Tides", [Section("Today", rows)])` puts rows, like a panel's, on a page over the story, and
prints them in a terminal. What is pressed on it is a command, which can show the sheet again to redraw it.
Give the command that shows it as `again`, and a browser keeps it up to date, and closes it once that command no longer
shows a sheet.
`game.add_shortcut("Tides", "chart")` puts a button for a command at the top of the screen.

`game.add_slot(choice_slot("tune", "a tune", choices, "Nobody knows “{}”."))` lets a command ask for one of a list,
where `choices(reader)` gives each value the names it goes by.

`games/cairnhold` uses all of them, and `tests/test_bodies.py` shows each alone.

### If people should always have work

`game.allow_errands()` adds the content type `errand`: a small job that someone always has more of. An errand lists what it can
turn out to be, and each time one is picked that isn't what it was the last time. Players get *work*, *accept*,
*decline* and *give up*, and a place in their journal for what they have on.

```yaml
fruit:
  name: Something for the counter
  giver: post.clerk
  goal: bring
  asks: ["I could eat {what}."]
  thanks: ["Crunch."]
  tasks: [{item: post.apple, fewest: 1, most: 3}]
```

The goals `bring`, `deliver` and `visit` come with it. `game.add_goal("landed", "Land {what}.", "item", Landed, count)` adds one of
yours, where `count(world, event)` yields `(player id, content id, how many)`. `each` pays for every one that was asked for, `when` keeps a
task from people who couldn't do it, and `fit` says what a thing must be besides the right kind. `tests/test_errands.py` tries all of it in a post office.

### If people play together

Each of these is asked for in `build`, and brings its own commands:

- `game.allow_groups(GroupKind("crew"), GroupKind("club", lasting=True))` lets players band together for an evening, or for
  good. `companions(world, who)` is everyone here in the same one for the evening. Content can ask with `together` and
  `in_group`, and keep a tally for a group with `mark_group`.
  Give a kind `bank=200, bank_at="bank"` and it can keep money and up to 200 things together, in rooms tagged `bank`. That needs mail.
  With `projects=True` as well, its members can work towards something together, made with the content type `project`:

```yaml
stage:
  name: A Stage
  summary: Nobody can see the pigs from the back.
  asks:
    - {money: 60}
    - {item: fair.apple, count: 3}
    - {goal: visit, room: fair.pen, count: 4}
  brings: You can carry more.
  lends: {capacity: 7}
```

  Money and things are handed in at the bank. A `goal` is counted for all the members together, and can be any that errands use, besides
  those that one person has to finish alone. The condition `project_done` lets a room or a conversation show what a player's group has done.
- A quest's stage with `shared: true` brings along any companions who are there and just as far. Its `do` runs for each.
  Leave it out where each should choose for themselves.
- `game.use_money(Money(has, give, say, units))` says what people pay each other with, so that it can be sent, traded and paid as rent.
- `game.allow_mail(at="post")` lets them write to anyone, and send parcels from rooms tagged `post`. Your own rules can
  write too, with `send_letter`.
- `game.allow_trades()` lets two of them exchange things once both agree.
- `game.allow_property()` adds the content type `property`, and needs mail:

```yaml
loft: {name: The Hay Loft, at: fair.field, rooms: [fair.loft], price: 10, days: 30}
locker: {name: The Locker, at: fair.field, chest: fair.locker, price: 30}
```

`tests/fair_game.py` is a small game with all of them, and Cairnhold's stalls are built on a property's chest.

Players can delete a character. The engine takes what they carried, and any mention of them in anyone's components, but only your game knows
what else they leave behind. `game.on_farewell(function)` calls `function(world, who)` just before they go.

### If there are sides to take

`game.allow_factions()` adds the content type `faction`, and *factions* to see where you stand:

```yaml
gardeners:
  name: the Gardeners
  summary: They want everything to grow.
  lead: Somebody is singing behind the greenhouse.
  ranks:
    - {name: Weeder, at: 0}
    - {name: Pruner, at: 100, says: You may use the shed., lends: {capacity: 10}}
  rivals: {town.pavers: 50}
```

The effect `standing` has a faction think better or worse of someone, and its rivals take a share of any good the other way. `join_faction` and
`leave_faction` do as they say. The conditions `standing` and `member` go anywhere that `when` does, so a door, a shop's room or an
answer in a conversation can be for members only, or for those of some rank. In Python there are `please`, `standing_of`,
`faction_of` and `rank_of`.

Two factions can fight over something, made with the content type `contest`:

```yaml
ground:
  name: the good ground
  summary: It drains.
  sides:
    - {faction: fair.pigs, wins: The good ground is full of pigs., brings: It is all mud., lends: {capacity: 3}}
    - {faction: fair.goats, wins: The good ground is full of goats., brings: It is all bare.}
  ends: Nobody has the good ground.
```

Whatever pleases one side pushes the scale its way, whoever does it. A side that gets `needs` ahead takes it, and has it until its lead is gone. The lead
`fades` a little each day. The condition `holds` is the same for everyone, so it can change a room's description, or open a road with
`hidden: {not: {holds: {contest: fair.ground, faction: fair.pigs}}}` on an exit. Nobody is ever sent by a road that is hidden from them.

### If players use other words

`game.add_urgent(urgent)` says what `urgent(world, player)` thinks someone must be able to type in a hurry. One letter
and Tab is then enough.

`game.also_say("back", "flee", "run away")` adds words for a command that is there already. `game.add_answerer(answer)`
answers what NPCs are asked about and have no words for: `answer(world, player, npc, topic)` returns true when it has replied. With
`first=True` it is asked before they say what they know.

## 7. Check it

```sh
inkwold check hothouse
```

It finds mistakes in content, and places where the content and the Python disagree: a `start_room`
that doesn't exist, a file no content type reads, a mechanic without a help topic. It also plays
`playthrough.txt`, if there is one. For an example that lives in this repository, run `uv run python -m tools.reference` too,
which adds its commands and rules to the reference pages.

While you play, errors go to `hothouse/var/hothouse.log`, or to the terminal with `inkwold serve hothouse --log -`. A rule
that fails is noted there and skipped, and the world goes on. An administrator can read the last few
with `admin problems`.

## Giving it a look

Put `theme.css` in `hothouse/web/`, with any fonts and pictures. It is loaded after the engine's
style sheet and served from `/game/`. Most of the work is setting these:

```css
:root {
  --ground: light-dark(#eef2ec, #10160f);
  --sheet: light-dark(#fbfdf9, #182017);
  --ink: light-dark(#142013, #dde8d9);
  --dim: light-dark(#51604e, #9aab95);
  --rule: light-dark(#c3cfbf, #324030);
  --accent: light-dark(#2f6b2a, #8fd485);
  --display: Georgia, serif;
}
```

Give both values to `light-dark()`. Text needs a contrast of 4.5 to 1 on `--ground` and `--sheet`, and the
browser tests measure it for the games here.

## Rules worth knowing before you write more

- **All change goes through the simulation.** Commands, systems and jobs may change the world. Conditions,
  narrators and panels only read it.
- **Use `world.rng`, never `random`, and `world.tick`, never the clock.** That is what makes a recording
  replay to the same end.
- **Keep state in components.** Anything else is forgotten on restart. Fields are plain numbers, words,
  lists, dicts and other dataclasses. Adding a field with a default is safe on an existing world.
- **Emit an event when something happens.** Narration, memory, quests and triggers all hang off
  events, so they work with yours at once. NPCs who see an event with `memorable = True` remember who did
  what. To say it in your game's own words, or to remember something else, use `game.add_witness`, as The
  Long Ebb's `deeds.py` does. Its rumors are built on that, and belong to that game.
- **Refuse with a guard.** `game.add_guard("take", guard)` stops the thing and gives the reason. Guards cover
  `move`, `take`, `drop` and `give`.
- **Later is a job.** `world.schedule(30, "wilt", {...})` survives a restart. A sleep doesn't exist.

The Long Ebb's `tide.py` is a good next thing to read, and then `rumor.py`.
