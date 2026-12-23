"""A party that fights together: it frees whoever is held, and shoves what takes several."""

from __future__ import annotations

from random import Random

from engine.api import most, shift, task_of
from engine.simulation import Simulation
from games.cairnhold.skills.definitions import Learned
from tests.cairn import cairnhold, put
from tests.heroes import LAPSE, REACT, Hero
from tests.walker import arrive

type Kit = tuple[dict[str, int], tuple[str, ...], dict[str, int], tuple[str, ...]]

KITS: dict[str, Kit] = {
    "seasoned": (
        {"ways.arms": 32, "ways.guard": 26},
        ("iron_sword", "iron_shield", "mail", "cap", "boots"),
        {"health": 4, "stamina": 2},
        ("firm_grip", "braced", "follow_through", "settled_shield", "long_wind"),
    ),
    "strong": (
        {"ways.arms": 45, "ways.guard": 40},
        ("steel_sword", "steel_shield", "plate", "helm", "greaves"),
        {"health": 7, "stamina": 3},
        (
            "firm_grip",
            "braced",
            "follow_through",
            "settled_shield",
            "long_wind",
            "wide_arc",
            "answer",
            "unmoved",
        ),
    ),
}
NAMES = ("Ada", "Bram", "Cy", "Dot", "Eli")
LONGEST = 900


def outfit(who: Hero, kit: str) -> None:
    """Make someone as good, and as well dressed, as people are at some point in the game."""
    skills, gear, grown, perks = KITS[kit]
    learned, world = who.entity.need(Learned), who.simulation.world
    learned.skills.update(skills)
    learned.grown.update(grown)
    learned.perks = [f"ways.{perk}" for perk in perks]
    for each in gear:
        world.spawn(f"craft.{each}", who.id)
        who.quick(f"wear {world.name(world.items(who.id)[-1])}")
    for gauge in ("health", "stamina", "ember"):
        shift(world, who.entity, gauge, most(world, who.entity, gauge))


def band(size: int, kit: str, seed: int) -> list[Hero]:
    simulation = Simulation(*cairnhold(), seed=seed)
    people = []
    for i, name in enumerate(NAMES[:size]):
        walker = arrive(simulation, name)
        people.append(
            Hero(simulation, name, walker.lines, whim=Random(seed * 10 + i), stays=size > 1)
        )
    for other in people[1:]:
        people[0].quick(f"party invite {other.name}")
        other.quick("party join")
    people[0].wait(6)
    for who in people:
        outfit(who, kit)
    return people


def fight_together(people: list[Hero], room: str, *, helping: bool = True) -> tuple[bool, int]:
    """Whether they won, and how long it took. Without ``helping``, each looks after themselves."""
    for who in people:
        put(who, room)
    for who in people:
        who.square_up()
    answered: dict[str, int] = {}
    for second in range(LONGEST):
        people[0].wait(1)
        standing = [who for who in people if who.place == room]
        if not standing:
            return False, second
        if not standing[0].foes():
            return True, second
        for who in standing:
            if not _lend_a_hand(who, answered, helping=helping):
                who.act()
    return False, LONGEST


def _lend_a_hand(who: Hero, answered: dict[str, int], *, helping: bool) -> bool:
    """Do what the screen says is pressing, if it is something other than a plain answer."""
    world = who.simulation.world
    pressing = world.game.parser.pressing(world, who.entity)
    if "struggle" in pressing:
        if not who.busy("struggle") and who.now("stamina") >= 8:
            who.quick("struggle")
        return True
    if not helping:
        return False
    for line in pressing:
        if line.startswith("free "):
            if not who.busy("free") and not who.coming():
                who.quick(line)
                return True
            return who.busy("free")
    if pressing == ["shove"]:
        task = task_of(world, who.foes()[0])
        if task and answered.get(who.id) != task.ends and world.tick - task.began >= REACT:
            answered[who.id] = task.ends
            if who.whim.random() >= LAPSE and who.now("stamina") >= 12:
                who.quick("shove")
                return True
    return False
