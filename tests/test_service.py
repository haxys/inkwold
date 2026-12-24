"""The whole service, through real sockets."""

from __future__ import annotations

import asyncio
import json
import urllib.request
from pathlib import Path

import pytest

from engine.game import load_game
from engine.replay import Recorder, replay
from engine.server.host import Host, HostOptions
from tests.servers import Service, service
from tests.support import bench_game


async def test_two_players_talk_and_one_builds(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "builder:yard")
        bo = await world.join("Bo")
        await bo.type("say morning", "You say, “morning”")
        await ada.until(lambda: "Bo says, “morning”" in ada.lines)
        await ada.type("build set room here description A gate, newly painted.", "Drafted")
        await bo.type("look", "An iron gate")
        await ada.type("build publish", "Published 1 change")
        await bo.type("look", "newly painted")
        assert "newly painted" in (tmp_path / "content/yard/rooms.yaml").read_text("utf-8")
        assert "# A tiny world" in (tmp_path / "content/yard/rooms.yaml").read_text("utf-8")


async def test_progress_and_edits_survive_a_restart(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "builder:yard")
        await ada.type("take lamp", "You take")
        await ada.type("n", "Shed")
        await ada.type("talk to wren", "Morning, Ada")
        await ada.type("build create item yard.kite a paper kite", "Drafted")
        await ada.type("build publish", "Published")
        token = ada.token
        tick = world.host.simulation.world.tick
    async with service(tmp_path) as world:
        assert world.host.simulation.world.tick >= tick
        ada = await world.connect()
        await ada.send(t="hello", token=token)
        joined = await ada.message("joined")
        assert any("Morning, Ada" in str(line) for line in joined["lines"])
        await ada.type("1", "Bring me a red apple")
        await ada.type("i", "oil lamp")
        await ada.type("build find kite", "yard.kite")


async def test_a_crash_loses_nothing(tmp_path: Path) -> None:
    """Abandon a running host without stopping it, then recover from its files."""
    game = bench_game()
    options = HostOptions(tmp_path, watch=False, checkpoint_seconds=3600)
    from engine.inputs import Join, Leave, Say, Tick

    host = Host(game, options)
    host.checkpoint()
    for item in (Join(name="Ada"), Say(player="player/ada", text="take lamp"), Tick(), Tick()):
        host.submit(item)
    host.store.flush()
    host.simulation.apply(Leave(player="player/ada"))
    expected = host.simulation.world.digest()
    recovered = Host(bench_game(), options)
    assert recovered.simulation.world.digest() == expected
    recovered.store.close()
    host.store.close()


async def test_disk_edits_hot_reload_and_mistakes_do_not(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "admin")
        path = tmp_path / "content/yard/rooms.yaml"
        path.write_text(path.read_text("utf-8").replace("An iron gate", "A gold gate"), "utf-8")
        await ada.until(lambda: "gold" in str(ada.view.get("place")))
        path.write_text(path.read_text("utf-8").replace("  name: Gate\n", "  nam: Gate\n"), "utf-8")
        await asyncio.sleep(1.5)
        await ada.type("look", "A gold gate")
        await ada.type("admin problems", "did you mean 'name'?")


async def test_playtests_are_private(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "builder:yard")
        bo = await world.join("Bo")
        await ada.type("build create npc yard.moth Moth", "Drafted")
        await ada.type("build playtest", "private copy")
        await ada.type("look", "Moth is here")
        await ada.type("take lamp", "You take")
        assert "Moth" not in await bo.type("look", "Ways out") + str(bo.lines)
        await ada.type("build leave", "back in the shared world")
        await ada.type("i", "carrying nothing")


async def test_passwords_tokens_and_limits(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.send(t="password", password="correct horse")
        await ada.type("say hi", "You say")
        thief = await world.connect()
        await thief.send(t="start", name="ada")
        await thief.message("password_needed")
        await thief.send(t="start", name="ada", password="wrong wrong")
        refusal = await thief.message("refused")
        assert "don't match" in refusal["message"]
        account = world.host.store.account("ada")
        assert account is not None
        assert (account.password or "").startswith("$argon2id$")
        again = await world.join("Ada", password="correct horse")
        assert (await ada.message("bye"))["message"] == "You connected from somewhere else."
        for index in range(60):
            await again.send(t="line", text=f"say {index}")
        await again.until(lambda: "Slow down a little." in again.lines)


async def test_an_open_sheet_is_redrawn_until_there_is_none(tmp_path: Path) -> None:
    async with service(tmp_path, load_game("cairnhold")) as world:
        ada = await world.join("Ada")
        await ada.send(t="redraw", text="past")
        await ada.until(lambda: "Who were you?" in ada.lines)
        assert "sheet_over" not in {message["t"] for message in ada.messages}
        await ada.type("past hedge healer", "You were a hedge healer.")
        await ada.send(t="redraw", text="past")
        await ada.message("sheet_over")
        await ada.type("say hi", "You say")
        assert sum("You were a hedge healer." in line for line in ada.lines) == 1


@pytest.mark.parametrize("payload", ["nonsense", "{}", '{"t":"line"}', '{"t":"form"}', "[" * 5000])
async def test_malformed_messages_are_refused_calmly(tmp_path: Path, payload: str) -> None:
    async with service(tmp_path) as world:
        ada = await world.connect()
        await ada.socket.send(payload)
        assert await ada.message("refused")
        await ada.send(t="start", name="Ada")
        await ada.message("joined")


async def test_other_sites_cannot_open_a_socket(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        with pytest.raises(Exception, match=r"403|1008"):
            await world.connect(origin="https://elsewhere.example")


async def test_pages_metrics_and_headers(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        await world.join("Ada")

        def fetch(path: str) -> tuple[str, dict[str, str]]:
            with urllib.request.urlopen(world.url + path) as reply:
                return reply.read().decode(), dict(reply.headers)

        page, headers = await asyncio.to_thread(fetch, "/")
        assert "command line" in page
        assert (
            "script-src 'self'"
            in {k.lower(): v for k, v in headers.items()}["content-security-policy"]
        )
        metrics, _ = await asyncio.to_thread(fetch, "/metrics")
        assert "inkwold_players 1" in metrics
        assert json.loads((await asyncio.to_thread(fetch, "/health"))[0])["ok"]


class Terminal:
    """A plain terminal, which knows only what it is sent."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader, self.writer = reader, writer

    @classmethod
    async def open(cls, world: Service) -> Terminal:
        return cls(*await asyncio.open_connection("127.0.0.1", world.terminal))

    async def expect(self, words: str) -> str:
        """Everything up to and including some words."""
        async with asyncio.timeout(5):
            return (await self.reader.readuntil(words.encode())).decode("utf-8", "ignore")

    def type(self, words: str) -> None:
        self.writer.write(f"{words}\r\n".encode())

    async def rest(self) -> str:
        """What is still said before the connection closes."""
        async with asyncio.timeout(5):
            return (await self.reader.read()).decode("utf-8", "ignore")


async def test_a_terminal_is_told_where_it_is_once(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        cy = await Terminal.open(world)
        await cy.expect("What is your name?")
        cy.type("Cy")
        await cy.expect("password")
        cy.type("time")
        cy.type("quit")
        cy.type("quit")
        said = await cy.rest()
        assert "Ways out" not in said


async def test_nobody_leaves_a_terminal_for_good_without_being_told(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        cy = await Terminal.open(world)
        await cy.expect("What is your name?")
        cy.type("Cy")
        await cy.expect("can't come back as Cy")
        cy.type("quit")
        await cy.expect("again to leave Cy for good")
        cy.type("quit")
        assert "will be kept" not in await cy.rest()

        back = await Terminal.open(world)
        await back.expect("What is your name?")
        back.type("Cy")
        await back.expect("no password was ever")
        await back.expect("What is your name?")
        back.type("Dov")
        await back.expect("can't come back as Dov")
        back.type("password")
        await back.expect("New password:")
        back.type("correct horse")
        await back.expect("Your password is set")
        back.type("quit")
        assert "Your place will be kept" in await back.rest()

        again = await Terminal.open(world)
        await again.expect("What is your name?")
        again.type("Dov")
        await again.expect("Password:")
        again.type("correct horse")
        await again.expect("Ways out")
        again.writer.close()


async def test_a_password_typed_on_the_line_is_not_kept(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("password correct horse", "asked for it separately")
        await ada.message("ask_password")
        world.host.scrollback.save(world.host.sessions)
        kept = b"".join(path.read_bytes() for path in (tmp_path / "var").iterdir())
        assert b"correct horse" not in kept


async def test_what_you_can_do_is_not_a_name(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        player = await world.connect()
        await player.send(t="start", name="Look")
        assert "something you can do" in (await player.message("refused"))["message"]


async def test_plain_terminals_can_play(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        reader, writer = await asyncio.open_connection("127.0.0.1", world.terminal)

        async def expect(words: str) -> str:
            seen = ""
            async with asyncio.timeout(5):
                while words not in seen:
                    seen += (await reader.read(4096)).decode("utf-8", "ignore")
            return seen

        await expect("What is your name?")
        writer.write(b"\xff\xfb\x01Cy\r\n")
        await expect("iron")
        writer.write(b"take lamp\r\n")
        await expect("You take the")
        account = world.host.store.account("cy")
        assert account is not None
        world.host.set_grants(account, ["builder:yard"])
        writer.write(b"build edit item yard.lamp\r\n")
        await expect("name (required)")
        writer.write(b"brass lamp\r\n")
        await expect("description")
        writer.write(b"done\r\n")
        await expect("Saved as a draft")
        writer.write(b"build publish\r\n")
        await expect("Published")
        writer.close()
        assert "brass lamp" in (tmp_path / "content/yard/items.yaml").read_text("utf-8")


async def test_a_recorded_session_replays_identically(tmp_path: Path) -> None:
    from engine.inputs import Join, Say, Tick

    game = bench_game()
    recorder = Recorder(tmp_path / "session.jsonl")
    host = Host(game, HostOptions(tmp_path / "var", seed=9, watch=False), recorder)
    host.submit(Join(name="Ada"))
    for index in range(200):
        host.submit(Tick())
        host.submit(Say(player="player/ada", text=["n", "s", "e", "w", "take all"][index % 5]))
    await host.stop()
    outcome = replay(tmp_path / "session.jsonl", bench_game())
    assert outcome.identical
    assert outcome.inputs > 400


async def test_clocks_can_be_turned(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "admin", "builder:*")
        shared = world.host.simulation.world
        await ada.type("build clock 21:30", "Only a playtest's clock")
        await ada.type("build playtest", "private copy")
        await ada.type("build clock 21:30", "It is now 21:30")
        assert shared.clock < "21:00"
        await ada.type("build leave", "shared world")
        await ada.type("admin clock 25:00", "such as 06:30")
        await ada.type("admin clock 6:00", "It is now 06:00")
        assert shared.day == 2


async def test_a_new_role_works_at_once(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "admin")
        ben = await world.join("Ben", password="a long password")
        await ada.type("admin grant Ben builder:yard", "Ben now has")
        await ben.type("build", "yard")
        await ada.type("admin revoke Ben builder:yard", "no roles")
        assert world.host.sessions["player/ben"].author.grants == ()
