"""Finding out whether there is a newer Inkwold. Installing one is in ``test_install``."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from engine import updating
from engine.updating import HOME, Source, UpdateError, pinned, remembered, update

OLD, NEW = "a" * 40, "b" * 40


@pytest.fixture
def ran(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """An installed Inkwold 0.10.0, and what it would have run to update itself."""
    (tmp_path / "uv-receipt.toml").touch()
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setenv("INKWOLD_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(updating, "version", lambda: "0.10.0")
    monkeypatch.setattr(updating, "latest", lambda source: "0.10.0")
    monkeypatch.setattr(updating, "newest_commit", lambda source: NEW)
    monkeypatch.setattr(updating, "_fetch", lambda address: "package = []")
    monkeypatch.setattr(updating, "_uv", lambda: "uv")
    came_from(monkeypatch, f"{HOME}/releases/download/v0.10.0/inkwold.whl")
    ran: list[str] = []

    def run(what: str | list[str]) -> int:
        ran.append(str(what))
        return 0

    monkeypatch.setattr(updating, "_run", run)
    monkeypatch.setattr(updating, "_once_closed", run)
    return ran


def came_from(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    monkeypatch.setattr(updating, "installed_from", lambda: address)


@pytest.mark.parametrize("newest", ["0.9.1", "0.10.0"])
def test_the_newest_release_is_left_alone(
    newest: str, ran: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(updating, "latest", lambda source: newest)
    assert update() == 0
    assert "0.10.0 is the newest" in capsys.readouterr().out
    assert not ran


def test_a_branch_is_followed_until_told_otherwise(
    ran: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    update(f"{HOME}@dev")
    assert f"{HOME}/archive/{NEW}.zip" in ran[-1]
    came_from(monkeypatch, f"{HOME}/archive/{OLD}.zip")
    update()
    assert f"{HOME}/archive/{NEW}.zip" in ran[-1]
    came_from(monkeypatch, f"{HOME}/archive/{NEW}.zip")
    update()
    assert len(ran) == 2
    # The release is no newer by its number, and is still what was asked for.
    update(HOME)
    assert f"{HOME}/releases/latest/download/install" in ran[-1]
    assert remembered() == Source(HOME)


def test_a_branch_that_is_not_there_is_not_remembered(
    ran: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def none(source: Source) -> str:
        raise UpdateError("There is no branch called that.")

    monkeypatch.setattr(updating, "newest_commit", none)
    with pytest.raises(UpdateError):
        update(f"{HOME}@nope")
    assert remembered() == Source(HOME)
    assert not ran


def test_a_branch_brings_the_versions_it_was_tested_with() -> None:
    lock = """
    [[package]]
    name = "inkwold"
    version = "1.0"
    source = { editable = "." }
    [[package]]
    name = "pydantic"
    version = "2.14.4"
    source = { registry = "https://pypi.org/simple" }
    """
    assert pinned(lock) == "pydantic==2.14.4\n"


@pytest.mark.parametrize(
    ("words", "source"),
    [
        (HOME, Source(HOME)),
        (f"{HOME}/", Source(HOME)),
        (f"{HOME}.git", Source(HOME)),
        (f"{HOME}@dev", Source(HOME, "dev")),
        (f"{HOME}.git@claude/after-0.9.0", Source(HOME, "claude/after-0.9.0")),
        ("http://127.0.0.1:80/a/b@dev", Source("http://127.0.0.1:80/a/b", "dev")),
    ],
)
def test_addresses(words: str, source: Source) -> None:
    assert Source.read(words) == source


@pytest.mark.parametrize(
    "words", ["dev", "file:///etc/x", "http://a.example/b/c", f"{HOME}@'; exit #", f"{HOME}@"]
)
def test_an_odd_address_is_refused(words: str) -> None:
    with pytest.raises(UpdateError, match="not an address"):
        Source.read(words)


def test_it_says_when_it_cannot_ask() -> None:
    with pytest.raises(UpdateError, match="couldn't be read"):
        updating.latest(Source("http://127.0.0.1:9/a/b"))


def test_a_copy_of_the_source_is_not_replaced() -> None:
    with pytest.raises(UpdateError, match="git pull"):
        update()
