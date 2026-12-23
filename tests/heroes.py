"""Players who finish Cairnhold's main story on their own, each in their own way.

They type what a person could, no faster than one, and know only what is on the screen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from random import Random

from engine.api import Entity, level, most, number, task_of
from engine.play.routes import next_way
from engine.simulation import Simulation
from engine.world.names import room_id
from games.cairnhold.foes import about_to_hit
from games.cairnhold.purse import silver_of
from games.cairnhold.skills.definitions import GOOD, Learned, Perk, skill_of
from games.cairnhold.vitals.creatures import Blow, Foe
from tests.cairn import cairnhold
from tests.walker import Walker, arrive

THINK, REACT = 3, 2
"""Seconds a person takes over a command, and over a blow they see coming."""
FIGHT_LIMIT = 300
LAPSE = 0.25
"""How often they are looking at something else when a blow comes."""


@dataclass
class Hero(Walker):
    """Someone with a way of fighting, a shopping list and an order to learn things in."""

    gear: tuple[tuple[str, str, int], ...] = ()
    """Where to buy, what, and about what it costs, in order."""
    perks: tuple[str, ...] = ()
    grows: tuple[str, ...] = ("health",)
    casts: bool = False
    sneaks: bool = False
    fell: int = 0
    fights: int = 0
    whim: Random = field(default_factory=Random)
    log: list[str] = field(default_factory=list)
    answered: str = ""
    """Whose blow they have dealt with already."""
    tonics: bool = False
    stays: bool = False
    """Whether they stand by the others and never run."""

    def type(self, *commands: str) -> str:
        said = super().type(*commands)
        self.wait(THINK * len(commands))
        return said

    def quick(self, command: str) -> str:
        return super().type(command)

    # --- What they can see

    def now(self, gauge: str) -> float:
        return level(self.simulation.world, self.entity, gauge)

    def share(self, gauge: str) -> float:
        return self.now(gauge) / most(self.simulation.world, self.entity, gauge)

    def foes(self) -> list[Entity]:
        content = self.simulation.world.content
        kinds = {foe.npc for foe in content.all(Foe).values()}
        near = self.simulation.world.characters(self.entity.place or "")
        return [e for e in near if e.proto in kinds]

    def coming(self) -> tuple[str, Blow, int] | None:
        """The first blow on its way to them: whose, what, and how long there is."""
        world = self.simulation.world
        found = []
        for foe in self.foes():
            task = task_of(world, foe)
            if task and task.name == "blow" and about_to_hit(world, foe, self.id):
                blow = world.content.need(Blow, str(task.data["blow"]))
                found.append((task.ends - world.tick, foe.id, blow, blow.ready))
        if not found:
            return None
        left, who, blow, ready = min(found, key=lambda f: f[0])
        return (who, blow, left) if ready - left >= REACT else None

    # --- Fighting

    def rest(self) -> None:
        for _ in range(60):
            if min(self.share("health"), self.share("stamina"), self.share("ember")) > 0.95:
                return
            self.wait(5)

    def fight(self) -> bool:
        """Fight whatever is here until it is dead. False if they fell or had to run."""
        place = self.place
        self.square_up()
        for _ in range(FIGHT_LIMIT):
            self.wait(1)
            if self.place != place:
                self.fell += 1
                return False
            if not self.foes():
                return True
            self.act()
            if self.place != place:
                return False
        return False

    def square_up(self) -> None:
        """Start on whatever is here."""
        self.fights += 1
        self.answered = ""
        self.tonics = "tonic" in self.quick("inventory")
        self.quick("scorch" if self.casts else "attack")

    def act(self) -> None:
        """Spend a second of a fight."""
        blow = self.coming()
        if blow is None:
            self.answered = ""
        elif blow[0] != self.answered:
            self.answered = blow[0]
            self.answer(blow[1])
            return
        if self.share("health") < 0.4 and self.tonics:
            self.tonics = "drink" in self.quick("drink red tonic")
        elif self.share("health") < 0.45 and self.now("ember") >= 25 and not self.busy("cast"):
            self.quick("mend")
        elif self.share("health") < 0.25 and blow is None and not self.stays:
            self.flee()
        elif not self.busy("cast") and not self.busy("ready"):
            if self.casts and self.now("ember") >= 20:
                self.quick("scorch")
            elif not self.busy("swing"):
                self.quick("attack")

    def busy(self, name: str) -> bool:
        task = task_of(self.simulation.world, self.entity)
        return task is not None and task.name == name

    def answer(self, blow: Blow) -> None:
        if self.whim.random() < LAPSE:
            return
        breath = self.now("stamina")
        if blow.shove and (blow.shoves == 1 or self.stays) and breath >= 12:
            self.quick("shove")
        elif blow.block and breath >= 6:
            self.quick("block")
        elif breath >= 14:
            self.quick("dodge")

    def flee(self) -> None:
        way = {"pass.thicket": "west", "wood.dell": "north", "heights.hall": "south"}
        self.quick(way.get(self.place, "south"))

    def hunt(self, room: str) -> bool:
        """Go somewhere dangerous, rested, and deal with everything in it."""
        self.go("hold.hearth" if self.place.startswith("hold") else self.place)
        self.rest()
        if self.sneaks:
            self.quick("sneak")
        self.go(room)
        for _ in range(40):
            if self.foes():
                break
            self.wait(5)
        won = self.fight()
        self.improve()
        if self.place.startswith("hold"):
            self.rest()
        return won

    def go_quietly(self, room: str) -> None:
        """Slip from room to room at a walk. Stops if they are seen, and runs for it."""
        for _ in range(30):
            if self.place in (room, "hold.hearth"):
                return
            here, way = self.place, self.way_to(room)
            self.quick(way)
            self.wait(1)
            if self.place == here:
                self.flee()
                self.go("hold.hearth")

    def way_to(self, room: str) -> str:
        world = self.simulation.world
        return next_way(world, room_id(self.place), room_id(room), self.entity) or "look"

    # --- Getting on

    def improve(self) -> None:
        learned = self.entity.need(Learned)
        content = self.simulation.world.content
        while learned.growths:
            self.type(f"grow {self.grows[learned.rises // 5 % len(self.grows)]}")
        for ref in self.perks:
            perk = content.need(Perk, ref)
            able = skill_of(self.entity, perk.skill) >= perk.at
            if learned.points and able and ref not in learned.perks:
                self.type(f"learn {perk.name}")

    def shop(self) -> None:
        """Sell what they took, and buy the next things on their list."""
        self.find("hold.corvin")
        for what in ("pelts", "tusks", "hides", "silk", "purses", "skins", "teeth", "fangs"):
            self.type(f"sell all {what}")
        for keeper, item, price in self.gear:
            if silver_of(self.entity) < price:
                return
            if item in self.log:
                continue
            self.find(keeper)
            said = self.type(f"buy {item}")
            if "You buy" not in said:
                continue
            self.log.append(item)
            self.type(f"wear {item}")

    def devote(self) -> None:
        """Do what the screen suggests to whoever stops getting better at something."""
        learned = self.entity.need(Learned)
        for ref, now in list(learned.skills.items()):
            if now >= GOOD and ref not in learned.devoted:
                self.type(f"devote {ref.partition('.')[2]}")

    def skill(self, name: str) -> int:
        return skill_of(self.entity, name)

    def power(self) -> float:
        return number(self.simulation.world, self.entity, "power")


def hero(name: str, seed: int, **how: object) -> Hero:
    walker = arrive(Simulation(*cairnhold(), seed=seed), name)
    return Hero(walker.simulation, name, walker.lines, whim=Random(seed), **how)  # type: ignore[arg-type]


# --- Three ways through -----------------------------------------------------------------------

LADDER = ("pass.thicket", "wood.wallow", "wood.dell")
"""Where they get better, easiest first."""


def train(who: Hero, enough: dict[str, int], limit: int = 40) -> None:
    """Hunt, sell and spend until their skills are good enough. They move on as they win."""
    rung, streak = 0, 0
    for _ in range(limit):
        if all(who.skill(name) >= least for name, least in enough.items()):
            return
        if who.hunt(LADDER[rung]):
            streak += 1
        else:
            rung, streak = max(0, rung - 1), 0
        if streak == 2 and rung < len(LADDER) - 1:
            rung, streak = rung + 1, 0
        who.devote()
        who.shop()
    raise AssertionError(f"{who.name} is still no good at {enough} after {who.fights} fights")


def learn_the_way(who: Hero) -> None:
    who.type("take sword", "take shield", "take coat")
    who.type("hold sword", "hold shield", "wear coat")
    who.talk("hold.wenna", "I do want something", "Why is it getting lower?", "Then I'll look.")
    who.go("hold.records")
    who.type("read ledger")


def clear(who: Hero, room: str, tries: int = 12) -> None:
    """Win a fight that stands in the way, going back to get better after each loss."""
    for _ in range(tries):
        who.shop()
        who.go("hold.hearth")
        who.rest()
        who.go(room)
        who.rest()
        if not who.foes() or who.fight():
            return
        who.improve()
        who.hunt(LADDER[0])
    raise AssertionError(f"{who.name} can't get past {room}")


def by_strength(seed: int) -> Hero:
    """Armour, a sword, and a blow to end it."""
    who = hero(
        "Ada",
        seed,
        gear=(
            ("hold.bera", "iron sword", 60),
            ("hold.bera", "mail shirt", 85),
            ("hold.bera", "iron shield", 55),
            ("hold.bera", "iron cap", 30),
            ("hold.corvin", "leather boots", 30),
        ),
        perks=("ways.firm_grip", "ways.braced", "ways.follow_through", "ways.settled_shield",
               "ways.answer", "ways.long_wind", "ways.unmoved", "ways.wide_arc"),
        grows=("health", "health", "stamina"),
    )  # fmt: skip
    learn_the_way(who)
    train(who, {"ways.arms": 30, "ways.guard": 25})
    climb(who)
    who.talk("heights.hallin", "Not exactly", "The cold", "Your lamp is starving", "Stand back")
    if not who.fight():
        clear_lantern(who)
    who.type("break lamp")
    return home(who, "She's gone.")


def clear_lantern(who: Hero) -> None:
    for _ in range(12):
        who.improve()
        train(who, {"ways.arms": who.skill("ways.arms") + 3})
        climb(who)
        who.rest()
        who.talk("heights.hallin", "Your lamp is starving", "Stand back")
        if who.fight():
            return
    raise AssertionError(f"{who.name} can't beat what guards the lamp")


def climb(who: Hero) -> None:
    clear(who, "heights.bridge")
    for _ in range(12):
        who.go("heights.forecourt")
        who.rest()
        who.type("north")
        if who.foes() and not who.fight():
            who.improve()
            clear(who, "heights.bridge")
            continue
        who.improve()
        who.go("heights.lantern")
        return
    raise AssertionError(f"{who.name} can't get through the hall")


def by_ember(seed: int) -> Hero:
    """Fire for what is in the way, and the rest of it for the lamp."""
    who = hero(
        "Bryn",
        seed,
        casts=True,
        gear=(
            ("hold.corvin", "ash staff", 45),
            ("hold.wenna", "lined robe", 55),
            ("hold.corvin", "leather boots", 30),
            ("hold.wenna", "warder's cloak", 100),
        ),
        perks=("ways.kindled", "ways.steady_light", "ways.flare", "ways.cold_snap", "ways.shell",
               "ways.quick_hands"),
        grows=("ember", "health"),
    )  # fmt: skip
    learn_the_way(who)
    train(who, {"ways.flame": 40})
    climb(who)
    who.talk("heights.hallin", "Not exactly", "The cold", "Could I fill it", "I'll feed")
    who.rest()
    assert "too" not in who.type("feed lamp")
    return home(who, "All of it.")


def by_guile(seed: int) -> Hero:
    """Unseen past everything, and away with it in cupped hands."""
    who = hero(
        "Cass",
        seed,
        sneaks=True,
        gear=(
            ("hold.corvin", "leather hood", 30),
            ("hold.bera", "iron knife", 35),
            ("hold.corvin", "leather boots", 30),
        ),
        perks=("ways.soft_step", "ways.from_the_dark", "ways.half_turn", "ways.gone"),
        grows=("health", "stamina"),
    )
    learn_the_way(who)
    train(who, {"ways.shadow": 26})
    for _ in range(40):
        who.go("hold.hearth")
        who.rest()
        who.go("pass.cairn")
        who.quick("sneak")
        who.go_quietly("heights.lantern")
        if who.place == "heights.lantern":
            break
    who.talk("heights.hallin", "Not exactly", "The cold", "Come down with me", "(Shadow)")
    return home(who, "Will she")


def home(who: Hero, said: str) -> Hero:
    who.go("hold.tower")
    who.talk("hold.wenna", said)
    return who


WAYS = {"strength": by_strength, "ember": by_ember, "guile": by_guile}
