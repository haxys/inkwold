"""Saving writes what has changed, all of it, and nothing else."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from engine.inputs import Join, Leave, Say
from engine.server.host import Host
from engine.world.components import Claim, Memory
from tests.test_recovery import crash, open_host, type_


def watch(host: Host) -> None:
    """Save, and from then on keep a list of what is written."""
    host.checkpoint()
    host.store.db.execute("CREATE TEMP TABLE IF NOT EXISTS wrote (id TEXT)")
    host.store.db.execute(
        "CREATE TEMP TRIGGER IF NOT EXISTS note AFTER INSERT ON entity "
        "BEGIN INSERT INTO wrote VALUES (new.id); END"
    )


def writes(host: Host) -> set[str]:
    """What the next save writes."""
    host.store.db.execute("DELETE FROM wrote")
    host.checkpoint()
    return {id for (id,) in host.store.db.execute("SELECT id FROM wrote")}


async def test_only_what_changed_is_written(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    for name in ("Ada", "Bram"):
        host.submit(Join(name=name))
    host.submit(Leave(player="player/bram"))
    watch(host)
    assert writes(host) == set()
    type_(host, "take lamp")
    wrote = writes(host)
    assert "player/ada" in wrote
    assert "player/bram" not in wrote
    crash(host)


async def test_a_change_deep_inside_is_noticed(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    world = host.simulation.world
    wren = next(e for e in world.of_kind("npc"))
    wren.need(Memory).claims["x"] = Claim("x", "gave", "player/ada")
    watch(host)
    wren.need(Memory).claims["x"].confidence -= 1
    assert writes(host) == {wren.id}
    before = world.digest()
    crash(host)
    assert open_host(tmp_path).simulation.world.digest() == before


async def test_what_is_gone_stays_gone(tmp_path: Path) -> None:
    host = open_host(tmp_path)
    host.submit(Join(name="Ada"))
    type_(host, "take lamp")
    world = host.simulation.world
    host.checkpoint()
    lamp = world.items("player/ada")[0]
    world.destroy(lamp)
    host.checkpoint()
    crash(host)
    again = open_host(tmp_path)
    assert lamp.id not in again.simulation.world.entities
    ids = {id for (id,) in again.store.db.execute("SELECT id FROM entity")}
    assert lamp.id not in ids
    crash(again)


async def test_a_save_that_fails_is_made_good_by_the_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = open_host(tmp_path)
    host.submit(Join(name="Ada"))
    host.checkpoint()
    host.submit(Say(player="player/ada", text="take lamp"))

    def full(key: str, value: object) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(host.store, "set_meta", full)
        with pytest.raises(sqlite3.OperationalError):
            host.checkpoint()
    host.checkpoint()
    crash(host)
    world = open_host(tmp_path).simulation.world
    assert [world.name(item) for item in world.items("player/ada")] == ["oil lamp"]
