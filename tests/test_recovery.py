"""Stopping without warning, and starting again."""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
from itertools import pairwise
from pathlib import Path

import pytest
from ruamel.yaml import YAML
from websockets.exceptions import InvalidStatus

from engine.cli import main, taken
from engine.inputs import Join, Leave, Say, Tick
from engine.replay import Recorder, replay
from engine.server.host import Host, HostOptions
from engine.world.components import Presence
from tests.servers import service
from tests.support import BENCH, bench_game


def open_host(folder: Path, recorder: Recorder | None = None) -> Host:
    content = folder / "content"
    if not content.exists():
        shutil.copytree(BENCH, content)
    options = HostOptions(folder / "var", watch=False, checkpoint_seconds=3600)
    game = bench_game(content)
    game.add_job("nothing", lambda world, data: None)
    return Host(game, options, recorder)


def crash(host: Host) -> None:
    """What the disk holds once the last writes are flushed, and nothing tidied up."""
    host.store.flush()
    host.store.db.close()


def type_(host: Host, *lines: str) -> None:
    for line in lines:
        host.submit(Say(player="player/ada", text=line))


def rewrite(folder: Path, old: str, new: str) -> None:
    path = folder / "content/yard/rooms.yaml"
    before = path.read_text("utf-8")
    assert old in before
    path.write_text(before.replace(old, new), "utf-8")


async def test_nothing_is_replayed_twice(tmp_path: Path) -> None:
    """A crash after a second save, with something still due to happen."""
    host = open_host(tmp_path)
    host.checkpoint(content=True)
    host.submit(Join(name="Ada"))
    type_(host, "take lamp", "n")
    host.simulation.world.schedule(5, "nothing", {"who": "ada"})
    for _ in range(3):  # Time would pass twice if a save left the journal as it was.
        host.submit(Tick())
    host.checkpoint()
    host.submit(Tick())
    type_(host, "s")
    host.submit(Leave(player="player/ada"))
    expected = host.simulation.world.digest()
    crash(host)
    again = open_host(tmp_path)
    assert again.simulation.world.digest() == expected
    assert len(again.simulation.world.header()["agenda"]) == 1
    again.store.close()


async def test_edits_made_while_down_come_after_the_journal(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    host.checkpoint(content=True)
    host.submit(Join(name="Ada"))
    way, _ = next(iter(host.content.entries[("room", "yard.gate")].raw["exits"].items()))
    type_(host, way)
    stood = host.simulation.world.entities["player/ada"].place
    assert stood != "room/yard.gate"
    crash(host)
    rewrite(tmp_path, f"{way}:", "sideways:")
    again = open_host(tmp_path)
    assert again.simulation.world.entities["player/ada"].place == stood
    assert "sideways" in again.content.entries[("room", "yard.gate")].raw["exits"]
    again.store.close()


async def test_a_file_broken_while_down_keeps_its_last_good_version(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    host.checkpoint(content=True)
    rooms = {k for k in host.content.entries if k[0] == "room"}
    crash(host)
    path = tmp_path / "content/yard/rooms.yaml"
    path.write_text(path.read_text("utf-8") + "\noops: [\n", "utf-8")
    again = open_host(tmp_path)
    assert {k for k in again.content.entries if k[0] == "room"} == rooms
    assert any("not valid YAML" in str(p) for p in again.problems)
    again.store.close()


async def test_numbering_goes_on_from_what_a_client_has_read(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("look", "Ways out")
        again = await world.connect()
        await again.send(t="hello", token=ada.token, seen=5000)
        await again.message("joined")
        await again.type("look", "Ways out")
        numbers = [x["n"] for m in again.messages for x in m.get("lines", ())]
        assert min(numbers) > 5000


async def test_a_returning_client_is_sent_exactly_what_it_missed(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("look", "Ways out")
        await ada.type("inventory", "carrying")
        numbers = [x["n"] for m in ada.messages for x in m.get("lines", ())]
        again = await world.connect()
        await again.send(t="hello", token=ada.token, seen=numbers[-3])
        await again.message("joined")
        await again.type("time", ":")
        sent = [x["n"] for m in again.messages for x in m.get("lines", ())]
        assert sent[:2] == numbers[-2:]


async def test_the_clock_and_saving_survive_a_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with service(tmp_path, speed=20) as world:
        host = world.host
        submit, failures = host.submit, iter([True, False])

        def faulty(item: object) -> None:
            if isinstance(item, Tick) and next(failures, False):
                raise RuntimeError("disk full")
            submit(item)  # type: ignore[arg-type]

        monkeypatch.setattr(host, "submit", faulty)
        start = host.simulation.world.tick
        async with asyncio.timeout(5):
            while host.simulation.world.tick < start + 3:
                await asyncio.sleep(0.05)
        assert host.recent.errors == 1
        assert host.healthy
        host._ticked -= 3600
        assert not host.healthy


async def test_a_recording_survives_a_crash(tmp_path: Path) -> None:
    tape = tmp_path / "tape.jsonl"
    host = open_host(tmp_path, Recorder(tape))
    host.submit(Join(name="Ada"))
    type_(host, "take lamp")
    with tape.open("a", encoding="utf-8") as file:
        file.write('{"type":"li')
    outcome = replay(tape, bench_game(tmp_path / "content"))
    assert (outcome.inputs, outcome.expected) == (2, "")
    host.store.close()
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    with pytest.raises(ValueError, match="not a recording"):
        replay(empty)


async def test_a_hostile_form_is_refused_before_it_is_read(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        nested = "a: &a [x,x,x,x,x,x,x,x,x]\n" + "".join(
            f"{b}: &{b} [{','.join(['*' + a] * 9)}]\n" for a, b in pairwise("abcdefgh")
        )
        stranger = await world.join("Mal")
        await stranger.send(t="form", type="room", id="yard.x", yaml=nested)
        await stranger.until(lambda: "permission" in json.dumps(stranger.messages), 2)
        builder = await world.join("Bea", "builder:yard")
        await builder.send(t="form", type="room", id="yard.x", yaml=nested)
        await builder.until(lambda: "not allowed" in json.dumps(builder.messages), 2)
        await builder.send(t="form", type="room", id="yard.x", yaml="[" * 500)
        await builder.until(lambda: "too deeply" in json.dumps(builder.messages), 2)


async def test_one_address_cannot_fill_the_door(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        world.host.lobby_each = 2
        await world.connect()
        await world.connect()
        with pytest.raises(InvalidStatus):
            await world.connect()


async def test_a_proxy_passes_on_real_addresses(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        await world.connect(**{"X-Forwarded-For": "203.0.113.9"})
        await asyncio.sleep(0.1)
        assert {s.address for s in world.host.lobby} == {"203.0.113.9"}


async def test_the_start_room_missing_from_disk_loses_nobody(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    host.checkpoint(content=True)
    for name in ("Ada", "Zed"):
        host.submit(Join(name=name))
    host.submit(Leave(player="player/zed"))
    type_(host, "take lamp")
    before = {id: host.simulation.world.dump_entities()[id] for id in ("player/ada", "player/zed")}
    path = tmp_path / "content/yard/rooms.yaml"
    source = path.read_text("utf-8")
    path.unlink()
    host.reload()
    assert any("yard.gate" in str(p) and "still in use" in str(p) for p in host.problems)
    path.write_text(source, "utf-8")
    host.reload()
    assert not host.problems
    after = host.simulation.world.dump_entities()
    assert {id: after[id] for id in before} == before
    host.store.close()


async def test_reordering_a_file_is_a_change_like_any_other(tmp_path: Path) -> None:
    tape = tmp_path / "tape.jsonl"
    host = open_host(tmp_path, Recorder(tape))
    host.checkpoint(content=True)
    host.submit(Join(name="Ada"))
    path = tmp_path / "content/yard/rooms.yaml"
    before = list(host.content.entries[("room", "yard.gate")].raw)
    yaml = YAML()
    rooms = yaml.load(path.read_text("utf-8"))
    rooms["gate"] = dict(reversed(list(rooms["gate"].items())))
    with path.open("w", encoding="utf-8") as file:
        yaml.dump(rooms, file)
    assert host.reload() == 1
    assert list(host.content.entries[("room", "yard.gate")].raw) == before[::-1]
    assert '"publish"' in tape.read_text("utf-8")
    live = host.content
    assert host.reload() == 0
    assert all(host.content.entries[k].definition is e.definition for k, e in live.entries.items())
    crash(host)
    again = open_host(tmp_path)
    assert list(again.content.entries[("room", "yard.gate")].raw) == before[::-1]
    again.store.close()


async def test_a_replay_that_differs_says_where(tmp_path: Path) -> None:
    tape = tmp_path / "tape.jsonl"
    host = open_host(tmp_path, Recorder(tape))
    host.submit(Join(name="Ada"))
    host.simulation.world.entities["player/ada"].vars["odd"] = 1  # Not through an input.
    assert host.recorder
    host.recorder.end(host.simulation)
    host.store.close()
    outcome = replay(tape, bench_game(tmp_path / "content"))
    assert not outcome.identical
    assert outcome.differs == ("player/ada",)


async def test_a_dropped_line_is_not_a_departure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("engine.server.host.GRACE_SECONDS", 0.6)
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        presence = world.host.simulation.world.entities["player/ada"].need(Presence)
        await ada.socket.close()
        await asyncio.sleep(0.2)
        assert presence.online
        await asyncio.sleep(0.8)
        assert not presence.online


def test_a_server_that_cannot_start_says_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    async def broken(host: Host) -> None:
        raise ValueError("the attic is full")

    monkeypatch.setattr(Host, "start", broken)
    monkeypatch.setattr("engine.cli.configure_logging", lambda file: None)
    line = ["inkwold", "--data", str(tmp_path), "serve", "dead_air", "--port", "0"]
    line += ["--telnet", "0"]  # The usual port may be in use by a game somebody is playing.
    monkeypatch.setattr("sys.argv", line)
    with pytest.raises(SystemExit) as stop:
        main()
    assert stop.value.code == 1
    assert "the attic is full" in capsys.readouterr().out


def test_a_port_left_a_moment_ago_is_free_and_one_in_use_is_not() -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert taken("127.0.0.1", port)
        caller = socket.create_connection(("127.0.0.1", port))
        answered, _ = server.accept()
        answered.close()  # Whoever hangs up first keeps the port waiting for a minute.
        assert caller.recv(1) == b""
        caller.close()
    assert not taken("127.0.0.1", port)
