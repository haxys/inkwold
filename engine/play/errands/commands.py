"""Commands for asking for work, taking it on and giving it up."""

from __future__ import annotations

from engine.content.rules import passes
from engine.play.errands.dealing import discuss, present, report, take_back
from engine.play.errands.definition import DELIVER, Errand
from engine.play.errands.offers import invent, mark
from engine.play.errands.work import Errands, Work, under_way
from engine.play.parsing.commands import Turn, command
from engine.play.parsing.reader import Reader
from engine.text import Line, join, link, text
from engine.world.names import npc_id

AT_ONCE = 4
"""How many errands someone can have on together."""
ANY = ("work", "job", "errand", "quest")
"""What people call a piece of work when they don't use its name."""
ASKING = ("any work", "is there any work", "do you have any work", "need any help", "can i help")


@command(
    "work",
    "",
    "{who:character}",
    "for|with {who:character}",
    help="Ask what needs doing here, and settle up for what you have done.",
    verbs=["jobs", "errands", "ask for work", "report", "hand in", "settle up", *ASKING],
    group="People",
    details="The same people always have more, and it is never quite the same. Work you have taken "
    "on is in your journal.",
)
def work(turn: Turn) -> None:
    world, player = turn.world, turn.player
    people = [turn.entity("who")] if turn.has("who") else turn.reader.npcs()
    heard = [discuss(world, player, npc) for npc in people]  # Everyone gets their say.
    if any(heard):
        return
    if turn.has("who"):
        turn.tell(f"{world.name(people[0])} has nothing for you just now.")
        return
    turn.tell("Nobody here has any work for you just now.")
    context = world.context(player)
    errands = [e for e in world.content.all(Errand).values() if passes(e.when, context)]
    for lead in dict.fromkeys(errand.lead for errand in errands if errand.lead):
        turn.tell(lead, "quiet")


@command(
    "accept",
    "",
    "{offer:offer}",
    help="Take on some work you have been offered.",
    verbs=["agree to", "take it on", "take on", "i'll do it"],
    group="People",
)
def accept(turn: Turn) -> None:
    world, player, state = turn.world, turn.player, turn.player.need(Errands)
    ref = _chosen_offer(turn, "accept")
    if not ref:
        return
    if len(state.jobs) >= AT_ONCE:
        turn.warn("You have enough on already. Finish something, or give it up.")
        return
    job = state.jobs[ref] = state.offers.pop(ref)
    taken = Work(world, player, ref, world.content.need(Errand, ref), job)
    if taken.errand.goal == DELIVER and taken.task.item:
        job.parcel = world.spawn(taken.task.item, player.id).id
    report(taken, "taken")
    turn.tell(taken.standing, "quiet")


@command(
    "decline",
    "",
    "{offer:offer}",
    help="Turn down some work, and hear about something else.",
    verbs=["refuse", "turn down", "something else", "ask for something else", "anything else"],
    group="People",
)
def decline(turn: Turn) -> None:
    world, player, state = turn.world, turn.player, turn.player.need(Errands)
    ref = _chosen_offer(turn, "decline")
    if not ref:
        return
    refused, errand = state.offers.pop(ref), world.content.need(Errand, ref)
    npc = world.get(npc_id(errand.giver))
    another = invent(world, player, ref, errand, refused) if npc else None
    if another and npc:
        present(another, npc)


@command(
    "give up",
    "",
    "{job:job}",
    help="Give up on some work you have taken on.",
    verbs=["abandon", "quit work on"],
    group="People",
    details="Nobody minds. Anything you were given to deliver goes back.",
)
def give_up(turn: Turn) -> None:
    world, player, state = turn.world, turn.player, turn.player.need(Errands)
    ref = _chosen(turn, "give up", "job", jobs(turn.reader), "You have no work on.")
    if not ref:
        return
    job = state.jobs.pop(ref)
    state.last[ref] = mark(job)
    given_up = Work(world, player, ref, world.content.need(Errand, ref), job)
    take_back(world, job)
    report(given_up, "given up")


def _chosen_offer(turn: Turn, verb: str) -> str:
    none = "Nobody here has offered you any work. Ask with “work”."
    return _chosen(turn, verb, "offer", offers(turn.reader), none)


def _chosen(turn: Turn, verb: str, slot: str, listed: dict[str, tuple[str, ...]], none: str) -> str:
    """What they named, or the only one there is. Otherwise says why not, and returns nothing."""
    if turn.has(slot):
        return str(turn.args[slot])
    if len(listed) == 1:
        return next(iter(listed))
    if listed:
        ways = [[link(names[0], f"{verb} {names[0]}")] for names in listed.values()]
        turn.show(Line("offers", [text("Which? "), *join(ways, "or"), text(".")]))
    else:
        turn.tell(none)
    return ""


def offers(reader: Reader) -> dict[str, tuple[str, ...]]:
    """The offers of whoever is here."""
    state = reader.player.get(Errands)
    here = {e.proto for e in reader.people()}
    found: dict[str, tuple[str, ...]] = {}
    for ref in state.offers if state else ():
        errand = reader.world.content.find(Errand, ref)
        if errand and errand.giver in here:
            found[ref] = (errand.name, *ANY)
    return found


def jobs(reader: Reader) -> dict[str, tuple[str, ...]]:
    return {w.ref: (w.errand.name, *ANY) for w in under_way(reader.world, reader.player)}
