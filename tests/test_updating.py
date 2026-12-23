"""Finding out whether there is a newer Inkwold. Installing one is in ``test_install``."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from engine import updating
from engine.updating import UpdateError, update


@pytest.fixture
def installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "uv-receipt.toml").touch()
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(updating, "version", lambda: "0.10.0")


@pytest.mark.usefixtures("installed")
@pytest.mark.parametrize("newest", ["0.9.1", "0.10.0"])
def test_the_newest_is_left_alone(
    newest: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(updating, "latest", lambda: newest)
    assert update() == 0
    assert "0.10.0 is the newest there is" in capsys.readouterr().out


@pytest.mark.usefixtures("installed")
def test_it_says_when_it_cannot_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKWOLD_RELEASES", "http://127.0.0.1:9/releases")
    with pytest.raises(UpdateError, match="couldn't be looked up"):
        update()


@pytest.mark.usefixtures("installed")
@pytest.mark.parametrize("place", ["file:///etc", "https://a.example/'; exit #"])
def test_an_odd_address_is_refused(place: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INKWOLD_RELEASES", place)
    with pytest.raises(UpdateError, match="INKWOLD_RELEASES"):
        update()


def test_a_copy_of_the_source_is_not_replaced() -> None:
    with pytest.raises(UpdateError, match="git pull"):
        update()
