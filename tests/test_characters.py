"""One person with several characters: one password, one connection, and separate lives."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from engine.inputs import Forget, Join
from engine.store import Store
from tests.servers import service
from tests.test_recovery import crash, open_host, type_


async def test_someone_new_has_a_life_of_their_own(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("take lamp", "You take")
        await ada.type("new character Nell", "Ways out")
        await ada.type("i", "carrying nothing")
        await ada.until(lambda: "inventory" in ada.view and not ada.view["inventory"]["items"])
        here = world.host.simulation.world
        assert [here.name(p) for p in here.players()] == ["Nell"]
        await ada.type("characters", "Nell, whom you are playing now.")
        await ada.type("play as ada", "Ways out")
        await ada.type("i", "oil lamp")
        assert [here.name(p) for p in here.players()] == ["Ada"]


async def test_any_of_their_names_and_the_one_password_will_do(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.send(t="password", password="correct horse")
        await ada.type("new character Nell", "Ways out")
        there = await world.join("ada", password="correct horse")
        assert (await ada.message("bye"))["message"] == "You connected from somewhere else."
        assert (await there.message("joined"))["player"]["name"] == "Ada"
        here = world.host.simulation.world
        assert [here.name(p) for p in here.players()] == ["Ada"]
        stranger = await world.connect()
        await stranger.send(t="start", name="Nell")
        await stranger.message("password_needed")


async def test_coming_back_is_to_whoever_was_played_last(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("new character Nell", "Ways out")
        back = await world.connect()
        await back.send(t="hello", token=ada.token)
        assert (await back.message("joined"))["player"]["name"] == "Nell"


async def test_names_and_numbers_have_limits(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        bram, ada = await world.join("Bram"), await world.join("Ada")
        await ada.type("new character bram", "That name is taken.")
        await ada.type("play as Bram", "You have no character called Bram.")
        await ada.type("new character X", "Names are 2 to 16 letters.")
        for name in ("Bea", "Cy", "Di", "Ed"):
            await ada.type(f"new character {name}", "Ways out")
        await ada.type("new character Flo", "You have 5 characters")
        await bram.type("say still here", "You say")


async def test_roles_and_sanctions_follow_the_person(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        root, ada = await world.join("Root", "admin"), await world.join("Ada")
        await ada.type("new character Nell", "Ways out")
        await root.type("admin mute ada 30", "Done.")
        await ada.type("say hi", "muted you")
        await ada.type("play as Ada", "Ways out")
        await ada.type("say hi", "muted you")
        await root.type("admin ban Nell", "Done.")
        await ada.message("bye")
        again = await world.connect()
        await again.send(t="hello", token=ada.token)
        await again.message("expired")
        await root.type("new character Rhea", "Ways out")
        await root.type("admin ban Root", "You can't do that to yourself.")


def test_an_older_database_is_brought_up_to_date(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;"
        "INSERT INTO meta VALUES ('schema', '1');"
        "CREATE TABLE account (name TEXT PRIMARY KEY, display TEXT NOT NULL, password TEXT,"
        " grants TEXT NOT NULL DEFAULT '[]', banned INTEGER NOT NULL DEFAULT 0,"
        " created REAL NOT NULL) STRICT;"
        "INSERT INTO account VALUES ('ada', 'Ada', 'secret', '[\"admin\"]', 0, 5.0);"
    )
    old.close()
    for _ in range(2):  # Once it is done, it stays done.
        store = Store(path)
        account = store.account("Ada")
        assert account is not None
        assert (account.password, account.grants) == ("secret", ["admin"])
        assert store.characters(account) == ["Ada"]
        store.close()


def test_a_newer_database_is_left_alone(tmp_path: Path) -> None:
    store = Store(tmp_path / "new.db")
    store.set_meta("schema", 99)
    store.close()
    with pytest.raises(RuntimeError, match="newer Inkwold"):
        Store(tmp_path / "new.db")


async def test_a_character_can_be_deleted_for_good(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada")
        await ada.type("take lamp", "You take")
        await ada.type("delete character Ada", "Play someone else first")
        await ada.type("new character Nell", "Ways out")
        await ada.type("delete character Bram", "You have no character called Bram.")
        await ada.type("delete character ada", "It can't be undone.")
        await ada.type("delete character ada please", "It can't be undone.")
        assert world.host.simulation.world.get("player/ada")
        await ada.type("delete character ada for good", "Ada is gone.")
        assert world.host.simulation.world.get("player/ada") is None
        await ada.type("play as Ada", "You have no character called Ada.")
        await ada.type("new character Ada", "Ways out")
        await ada.type("i", "carrying nothing")


async def test_nobody_else_can_have_the_name_an_account_goes_by(tmp_path: Path) -> None:
    async with service(tmp_path) as world:
        ada = await world.join("Ada", "admin")
        await ada.send(t="password", password="correct horse")
        await ada.type("new character Nell", "Ways out")
        await ada.type("new character Una", "Ways out")
        for name in ("Ada", "Nell"):
            await ada.type(f"delete character {name} for good", f"{name} is gone.")
        thief = await world.connect()
        await thief.send(t="start", name="Ada", password="something else")
        assert "taken" in (await thief.message("refused"))["message"]
        nell = await world.join("Nell")
        await nell.type("i", "carrying nothing")
        account = world.host.store.account("Una")
        assert account is not None
        assert account.grants == ["admin"]
        back = await world.join("Una", password="correct horse")
        assert (await back.message("joined"))["player"]["name"] == "Una"


async def test_someone_deleted_stays_so_after_a_crash(tmp_path: Path) -> None:

    host = open_host(tmp_path)
    host.checkpoint(content=True)

    host.submit(Join(name="Ada"))
    type_(host, "take lamp")
    host.submit(Forget(player="player/ada"))
    digest = host.simulation.world.digest()
    crash(host)
    again = open_host(tmp_path)
    assert again.simulation.world.digest() == digest
    again.store.close()
