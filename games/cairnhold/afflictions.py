"""Venom: harm that goes on after the blow, and the coating on a blade that carries it."""

from __future__ import annotations

from dataclasses import dataclass

from engine.api import Component, Entity, Game, World
from games.cairnhold.vitals.falling import hurt


@dataclass(slots=True)
class Ailing(Component):
    """Someone has venom in them."""

    harm: int = 0
    """How much it does each second."""
    until: int = 0
    by: str = ""


@dataclass(slots=True)
class Coated(Component):
    """A weapon has something on its edge."""

    harm: int = 0
    seconds: int = 0
    doses: int = 0
    """How many more blows will carry it."""


def poison(world: World, who: Entity, by: Entity, harm: int, seconds: int) -> None:
    """Put venom in someone. Worse takes the place of what is there."""
    ailing = who.need(Ailing)
    if harm >= ailing.harm or ailing.until <= world.tick:
        ailing.harm, ailing.by = harm, by.id
    ailing.until = max(ailing.until, world.tick + seconds)
    left = ailing.until - world.tick
    cost = f"It will cost you about {ailing.harm * left} Health over {left} seconds"
    world.tell(who, f"It has got into your blood. {cost}, unless you clear it.", "warning")


def cure(who: Entity) -> bool:
    """Take the venom out of someone. Returns whether there was any."""
    return who.drop(Ailing) is not None


def envenom(world: World, who: Entity, target: Entity) -> None:
    """Let what is on a weapon do its work, when a blow has landed."""
    for item in {e.id: e for e in world.worn(who).values()}.values():
        coat = item.get(Coated)
        if coat is None:
            continue
        coat.doses -= 1
        if coat.doses <= 0:
            item.drop(Coated)
            world.tell(who, f"The last of it is off your {world.name(item)}.", "quiet")
        ailing = target.need(Ailing)
        ailing.harm, ailing.by = max(coat.harm, ailing.harm), who.id
        ailing.until = world.tick + coat.seconds
        return


def _sicken(world: World) -> None:
    for who in [*world.players(), *world.of_kind("npc")]:
        ailing = who.get(Ailing)
        if ailing is None:
            continue
        if ailing.until <= world.tick:
            who.drop(Ailing)
            continue
        by = world.get(ailing.by)
        if by is not None:
            hurt(world, who, ailing.harm, by)
        elif world.tick % 2:
            hurt(world, who, ailing.harm, who)


def _look(world: World, viewer: Entity, thing: Entity) -> str:
    coat = thing.get(Coated)
    return f"There is venom on it, enough for {coat.doses} more." if coat else ""


def install(game: Game) -> None:
    game.add_component("ailing", Ailing)
    game.add_component("coated", Coated)
    game.add_system("venom", _sicken)
    game.add_describer(_look)
    game.add_mechanic("venom", "Venom goes on hurting after the blow that carried it.")
