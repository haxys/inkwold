"""Casting: a few seconds, some Ember, and one of the things in the spell list happens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import Field

from engine.api import (
    ContentType,
    Definition,
    Entity,
    Event,
    Game,
    Line,
    Reader,
    Refused,
    Row,
    Section,
    Turn,
    View,
    World,
    begin_task,
    choice_slot,
    command,
    lend,
    level,
    link,
    most,
    number,
    shift,
    show_sheet,
    text,
)
from games.cairnhold.afflictions import Ailing, cure
from games.cairnhold.fight.blows import Attack, set_upon, strike, unbalance
from games.cairnhold.fight.bouts import CASTING, pace, show
from games.cairnhold.fight.sides import may_harm, pick
from games.cairnhold.fight.swinging import broken
from games.cairnhold.shadow import take_unawares
from games.cairnhold.skills.definitions import Learned, Perk, SkillRef
from games.cairnhold.skills.growing import practise
from games.cairnhold.vitals.creatures import foe_of
from games.cairnhold.vitals.fights import Fight
from games.cairnhold.vitals.gauges import EMBER, HEALTH

CALM_FOR = 40
SCORCH, MEND = "ways.scorch", "ways.mend"


class Spell(Definition):
    """Something Ember can be made to do."""

    name: str
    """What players call it and type."""
    skill: SkillRef
    """The skill it belongs to, which grows with casting it."""
    summary: str
    """What it does, in a sentence."""
    gesture: str
    """What casting it looks like. Completes 'You ...', and others read it as 'Ada ...s'. Start
    with a verb: 'cup a light'."""
    cost: int = Field(ge=1, le=200)
    """The Ember it takes."""
    seconds: int = Field(default=2, ge=1, le=30)
    """How long it takes to cast."""
    known: bool = False
    """Whether everyone has it from the start."""
    harm: int = Field(default=0, ge=0, le=300)
    """Harm it does to one creature. Armour is no help."""
    verb: str = "burn"
    """The verb for that, as 'you' would do it."""
    everyone: bool = False
    """Whether it does its harm to everything here that means harm, or its good to everyone here."""
    breaks: bool = False
    """Whether it stops any blow that is on its way, and leaves whoever threw it open."""
    calms: bool = False
    """Whether a creature forgets why it was angry."""
    mends: int = Field(default=0, ge=0, le=300)
    """Health it gives back to the caster, or to a friend who is named."""
    lends: dict[str, float] = Field(default_factory=dict)
    """What it adds to the numbers of whoever it is cast on, for a while."""
    minutes: int = Field(default=24, ge=1, le=2000)
    """How long that lasts. Each is four seconds to the player."""

    @property
    def hostile(self) -> bool:
        """Whether it is thrown at someone and not given to them."""
        return bool(self.harm or self.breaks or self.calms)


@dataclass(frozen=True, slots=True, kw_only=True)
class Cast(Event):
    """Someone began to cast a spell."""

    kind = "cast"
    spell: str
    gesture: str


def known(world: World, who: Entity) -> list[str]:
    """The spells someone can cast."""
    learned = who.get(Learned)
    perks = [world.content.find(Perk, p) for p in learned.perks] if learned else []
    taught = {s for perk in perks if perk for s in perk.teaches} | set(
        learned.spells if learned else ()
    )
    return [ref for ref, s in world.content.all(Spell).items() if s.known or ref in taught]


def cost_of(world: World, who: Entity, spell: Spell) -> float:
    return max(1, spell.cost * (1 - number(world, who, "thrift") / 100))


def _begin(turn: Turn, ref: str) -> None:
    world, player, spell = turn.world, turn.player, turn.world.content.need(Spell, ref)
    if ref not in known(world, player):
        raise Refused(f"You don't know how to {spell.name}.")
    target = pick(turn) if spell.hostile else _friend(turn, spell)
    if level(world, player, EMBER) < cost_of(world, player, spell):
        raise Refused("You reach for the warmth in you, and there isn't enough of it yet.")
    player.need(Fight).guard = ""
    seconds = max(1, spell.seconds - int(number(world, player, "quick_hands")))
    data: dict[str, Any] = {"spell": ref, "target": target.id}
    if target.kind == "player" and spell.hostile:
        seconds += CASTING + pace(player, target)
        data["shown"] = True
        player.need(Fight).target = target.id
        show(world, player, target, f"gather {spell.name} between their hands")
    begin_task(world, player, "cast", seconds, data, "casting something")
    world.emit(Cast(actor=player.id, place=turn.here.id, spell=ref, gesture=spell.gesture))


def _friend(turn: Turn, spell: Spell) -> Entity:
    """Whoever a helpful spell is for, if it would do them any good."""
    world, player = turn.world, turn.player
    target = turn.entity("who") if turn.has("who") else player
    if target.kind != "player":
        raise Refused(f"{world.name(target)} has no use for it.")
    if _wasted(world, target, spell):
        whose = "You aren't" if target is player else f"{world.name(target)} isn't"
        raise Refused(f"{whose} hurt.")
    return target


def _wasted(world: World, who: Entity, spell: Spell) -> bool:
    """Whether a spell only mends, and there is nothing to mend."""
    whole = not who.has(Ailing) and level(world, who, HEALTH) >= most(world, who, HEALTH)
    return whole and bool(spell.mends) and not spell.lends


def _finish(world: World, who: Entity, data: dict[str, Any]) -> None:
    spell, target = world.content.find(Spell, str(data["spell"])), world.get(str(data["target"]))
    if spell is None or target is None or target.place != who.place:
        return
    cost = cost_of(world, who, spell)
    if level(world, who, EMBER) < cost:
        return
    if _wasted(world, target, spell):
        world.tell(who, "There is nothing left to mend, so you keep your Ember.", "quiet")
        return
    shift(world, who, EMBER, -cost)
    practise(world, who, spell.skill, 2 + spell.cost / 8)
    if spell.hostile:
        if may_harm(world, who, target) is None:
            _throw(world, who, target, spell)
    else:
        _give(world, who, target, spell)


def _throw(world: World, who: Entity, target: Entity, spell: Spell) -> None:
    first = take_unawares(world, who, target)
    if spell.harm:
        force = spell.harm * (1 + number(world, who, "spell_power") / 100) * (first or 1)
        attack = Attack(force, spell.verb, block=False, ember=True, unseen=bool(first))
        targets = [target]
        if spell.everyone:
            foes = [e for e in world.around(who) if foe_of(world, e)]
            targets += [e for e in foes if e is not target]
        for each in targets:
            strike(world, who, each, attack)
    if spell.breaks and world.get(target.id) and unbalance(world, who, target, anything=True):
        world.tell(who, f"The {world.name(target)} falters.")
    if spell.calms and world.get(target.id):
        fight = target.need(Fight)
        unbalance(world, who, target, anything=True)
        fight.calm, fight.target = world.tick + CALM_FOR, ""
        who.need(Fight).target = ""
        world.tell(who, f"The {world.name(target)} loses interest in you, for now.")
        return
    set_upon(world, who, target)


def _give(world: World, who: Entity, target: Entity, spell: Spell) -> None:
    share = spell.everyone or number(world, who, "shared")
    near = [e for e in world.around(who) if e.kind == "player"]
    for each in near if share else [target]:
        if spell.mends:
            _mend(world, who, each, spell)
        for name, by in spell.lends.items():
            lend(world, each, name, by, spell.minutes, kind=spell.id)
        if spell.lends:
            world.tell(each, spell.summary, "notice")
    if enemy := world.get(who.need(Fight).target):
        set_upon(world, who, enemy)


def _mend(world: World, who: Entity, friend: Entity, spell: Spell) -> None:
    by = spell.mends * (1 + number(world, who, "mend_power") / 100)
    before = level(world, friend, HEALTH)
    gained = shift(world, friend, HEALTH, by) - before
    cure(friend)
    whose = "Warmth goes through you" if friend is who else f"{world.name(who)} warms you"
    world.tell(friend, f"{whose}, and gives back {gained:.0f} Health.", "notice")


# --- Commands ---------------------------------------------------------------------------------


@command(
    "cast",
    "{spell:spell} at|on {who:character}",
    "{spell:spell}",
    help="Use your Ember. “Spells” lists what you know.",
    verbs=["invoke"],
    group="Fighting",
    details="Something hurtful goes at whatever you are fighting, and something helpful at you, "
    "unless you say otherwise. It takes a few seconds.",
)
def cast(turn: Turn) -> None:
    _begin(turn, turn.text("spell"))


@command(
    "scorch",
    "",
    "{who:character}",
    help="Burn something with your Ember. Armour and hide are no use against it.",
    verbs=["burn"],
    group="Fighting",
    details="It is short for “cast scorch”.",
)
def scorch(turn: Turn) -> None:
    _begin(turn, SCORCH)


@command(
    "mend",
    "",
    "{who:character}",
    help="Give yourself or someone else back some Health, with your Ember.",
    verbs=["heal"],
    group="Fighting",
    details="It is short for “cast mend”, and it clears venom too.",
)
def mend(turn: Turn) -> None:
    _begin(turn, MEND)


@command(
    "spells",
    help="See what you can do with your Ember.",
    verbs=["spellbook", "magic"],
    group="Knowing",
)
def spells(turn: Turn) -> None:
    world, player = turn.world, turn.player
    mine = known(world, player)
    rows = []
    for ref in mine:
        spell = world.content.need(Spell, ref)
        what = text(f"{spell.summary} {cost_of(world, player, spell):.0f} Ember.")
        rows.append(Row("", (link(spell.name, f"cast {spell.name}"), text(". "), what)))
    more = []
    for perk in world.content.all(Perk).values():
        for ref in perk.teaches:
            if ref not in mine and (found := world.content.find(Spell, ref)):
                words = text(f"{found.summary} It comes with {perk.name}.")
                more.append(Row(found.name.capitalize(), (words,)))
    sections = [Section("You know", tuple(rows))]
    if more:
        sections.append(Section("You could learn", tuple(more)))
    show_sheet(world, player, "Spells", sections, "spells")


def _cast(event: Cast, view: View) -> Line:
    verb, _, rest = event.gesture.partition(" ")
    words = f"{{actor {verb}}} {rest}."
    return view.line(event, words, "action")


def _choices(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {ref: (spell.name,) for ref, spell in reader.world.content.all(Spell).items()}


def install(game: Game) -> None:
    game.add_content_type(
        ContentType(
            "spell",
            Spell,
            "spells.yaml",
            "Something Ember can be made to do.",
            "name: glimmer\nskill: {skill}\nsummary: It is a little brighter.\n"
            "gesture: open a hand\ncost: 5\nlends: {stealth: -5}\n",
            shared=True,
        )
    )
    game.add_event(Cast, _cast)
    game.add_task("cast", _finish, broken)
    game.add_slot(choice_slot("spell", "a spell", _choices, "There's no spell called “{}”."))
    for each in (cast, scorch, mend, spells):
        game.add_command(each)
    game.add_shortcut("Spells", "spells")
    game.add_mechanic("spells", "Ember can burn, mend, ward and calm, once you know how.")
