"""Commands for trying a draft out where nobody else can see."""

from __future__ import annotations

from engine.content.definitions import Dialogue, Item, Npc, Quest, Room, read_time
from engine.content.yaml import dump_yaml
from engine.inputs import Join, Say, Summon, TurnClock
from engine.server.building.asking import building, named, show_code, show_problems
from engine.server.host import MAX_SANDBOXES
from engine.server.turns import SessionTurn
from engine.simulation import Simulation
from engine.studio.author import Rejected
from engine.text import strong, text


def _sandbox(turn: SessionTurn, only: tuple[str, str] | None = None) -> Simulation:
    """A private world with the author's drafts, so long as those (or ``only`` one) are sound."""
    content, problems = turn.studio.candidate(turn.author)
    fatal = [p for p in problems if p.fatal and only in (None, p.key)]
    if fatal:
        show_problems(turn, fatal)
        raise Rejected("Fix these first.")
    return Simulation(turn.host.game, content, seed=turn.host.simulation.world.tick + 1)


@building(
    "build preview",
    "{type:word} {id:word}",
    help="See a draft as a player would, without changing anything.",
)
def preview(turn: SessionTurn) -> None:
    type, id = named(turn)
    definition, problems = turn.studio.definition(turn.author, type, id)
    show_problems(turn, problems)
    if definition is None:
        return
    turn.tell(f"Preview of {type} {id}:", "notice")
    match definition:
        case Room() | Item() | Npc():
            _preview_in_world(turn, type, definition)
        case Dialogue():
            _preview_dialogue(turn, definition)
        case Quest():
            _preview_quest(turn, definition)
        case _:
            show_code(turn, dump_yaml(turn.studio.raw(turn.author, type, id)))


def _preview_dialogue(turn: SessionTurn, dialogue: Dialogue) -> None:
    for name, node in dialogue.nodes.items():
        turn.spans(strong(f"{name}: "), text(" ".join(passage.text for passage in node.say)))
        for option in node.options:
            turn.tell(f"  → {option.text}  [{option.go or 'ends'}]")


def _preview_quest(turn: SessionTurn, quest: Quest) -> None:
    for name, stage in quest.stages.items():
        words = " ".join(passage.text for passage in stage.journal)
        onward = ", ".join(step.to for step in stage.advance) or stage.ending or "no way on"
        turn.spans(strong(f"{name}: "), text(f"{words} → {onward}"))


def _preview_in_world(turn: SessionTurn, type: str, definition: Room | Item | Npc) -> None:
    """Look at a draft in a throwaway world."""
    simulation, name = _sandbox(turn, (type, definition.id)), turn.world.name(turn.player)
    simulation.apply(Join(name=name))
    player = simulation.world.entities[turn.player.id]
    look = "look"
    if isinstance(definition, Room):
        simulation.apply(Summon(player=player.id, room=definition.id))
    elif isinstance(definition, Item):
        look = f"look #{simulation.world.spawn(definition.id, player.id).id}"
    else:
        npc = simulation.world.npc(definition.id)
        if npc and npc.place and npc.place != player.place:
            simulation.apply(Summon(player=player.id, room=npc.place.removeprefix("room/")))
        look = f"look #npc/{definition.id}"
    for delivery in simulation.apply(Say(player=player.id, text=look)):
        turn.show(delivery.line)


@building(
    "build playtest",
    help="Step into a private copy of the world that includes your drafts.",
    verbs=["build test", "playtest"],
    details="Nobody else is there and nothing you do counts. The copy starts fresh. Type "
    "“build leave” to come back.",
)
def playtest(turn: SessionTurn) -> None:
    host, session = turn.host, turn.session
    running = sum(1 for s in host.sessions.values() if s.sandbox and s is not session)
    if running >= MAX_SANDBOXES:
        raise Rejected("Too many private worlds are open. Try again shortly.")
    room = turn.room or host.game.settings.start_room
    simulation = _sandbox(turn)
    turn.tell("You step into a private copy of the world. “build leave” brings you back.", "notice")
    session.enter_sandbox(simulation, room)


@building(
    "build leave",
    help="Come back from a playtest.",
    verbs=["build stop", "build return", "playtest stop"],
)
def leave(turn: SessionTurn) -> None:
    if turn.session.leave_sandbox():
        turn.tell("You are back in the shared world.", "notice")
    else:
        turn.tell("You aren't in a playtest.")


@building(
    "build clock",
    "{time:word}",
    help="Skip to a time of day in a playtest.",
    verbs=["playtest at"],
    details="For checking what a place is like at another hour. Only the private copy moves.",
    examples=["build clock 21:30"],
)
def clock(turn: SessionTurn) -> None:
    sandbox = turn.session.sandbox
    if sandbox is None:
        turn.tell("Only a playtest's clock can be moved. “build playtest” starts one.", "warning")
        return
    minute = read_time(turn.text("time"))
    if minute is None:
        turn.tell("Give a time such as 06:30 or 21:00.", "warning")
        return
    turn.session.hear(sandbox.apply(TurnClock(minute_of_day=minute)))
    turn.tell(f"It is now {sandbox.world.clock}.", "notice")
