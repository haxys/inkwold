"""A scripted player who finds their own way about, using only what a player can type."""

from __future__ import annotations

from engine.content.definitions import Quest
from engine.play.dialogue import options
from engine.play.routes import next_way
from engine.simulation import Simulation
from engine.world.components import Journal
from engine.world.names import npc_id, room_id
from tests.support import Typist, join

PATIENCE = 1500


class Stuck(AssertionError):
    """The script asked for something the game would not let a player do."""


class Walker(Typist):
    """Types commands, and waits out tides, shut shops and people who are elsewhere."""

    def go(self, room: str) -> str:
        """Walk to a room, waiting whenever the way is closed."""
        heard: list[str] = []
        for _ in range(PATIENCE):
            if self.place == room:
                return "\n".join(heard)
            way = next_way(self.simulation.world, room_id(self.place), room_id(room), self.entity)
            if way is None:
                raise Stuck(f"no way from {self.place} to {room}")
            before = self.place
            heard.append(self.type(way))
            if self.place == before:
                self.wait(5)
        raise Stuck(f"never got from {self.place} to {room}: {heard[-1] if heard else ''}")

    def find(self, npc: str) -> str:
        """Go to wherever someone is, following them if they move off."""
        heard = ""
        for _ in range(PATIENCE):
            person = self.simulation.world.entities[npc_id(npc)]
            place = (person.place or "").removeprefix("room/")
            if place == self.place:
                return heard
            way = next_way(self.simulation.world, room_id(self.place), room_id(place), self.entity)
            before = self.place
            heard += self.type(way or "look")
            if self.place == before:
                self.wait(5)
        raise Stuck(f"never caught up with {npc}")

    def until(self, words: str, command: str) -> str:
        """Repeat a command, with waits, until the reply contains some words."""
        said = ""
        for _ in range(PATIENCE // 5):
            said = self.type(command)
            if words in said:
                return said
            self.wait(5)
        raise Stuck(f"{command!r} never said {words!r}, last: {said}")

    def talk(self, npc: str, *replies: str) -> str:
        """Find someone and hold a conversation, choosing replies by their first words."""
        self.find(npc)
        name = self.simulation.world.name(npc_id(npc))
        said = self.type(f"talk to {name}")
        for reply in replies:
            world = self.simulation.world
            offered = [o.text for o in options(world, self.entity)]
            index = next((i for i, o in enumerate(offered, 1) if o.startswith(reply)), None)
            if index is None:
                raise Stuck(f"{npc} offers {offered}, not {reply!r}; they said: {said}")
            said += "\n" + self.type(str(index))
        return said

    def stage(self, quest: str) -> str:
        state = self.entity.need(Journal).quests.get(quest)
        return state.stage if state else ""

    def ending(self, quest: str) -> str:
        state = self.entity.need(Journal).quests.get(quest)
        return state.ending if state else ""


def arrive(simulation: Simulation, name: str = "Ada") -> Walker:
    typist = join(simulation, name)
    return Walker(simulation, name, typist.lines)


def endings(simulation: Simulation) -> set[tuple[str, str]]:
    """Every ending the content promises."""
    return {
        (ref, stage.ending)
        for ref, quest in simulation.world.content.all(Quest).items()
        for stage in quest.stages.values()
        if stage.ending
    }
