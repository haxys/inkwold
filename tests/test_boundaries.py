"""The import check catches what it claims to."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.boundaries import violations


def test_the_repository_keeps_its_layers() -> None:
    assert violations() == []


@pytest.mark.parametrize(
    ("path", "source", "expected"),
    [
        ("engine/a.py", "from games.x import y", "must not import games.x"),
        ("engine/a.py", "price_in_gold = 3", "genre word"),
        ("engine/a.py", "maxHp = 3", "genre word"),
        ("engine/web/app.js", "const goldCoins = 1;", "genre word"),
        ("engine/library/core/help.yaml", "body: Swords and gold", "genre word"),
        ("engine/world/a.py", "from engine.server.host import Host", "world is below server"),
        ("engine/play/a.py", "def f():\n    import engine.studio.forms", "play is below studio"),
        ("engine/novel.py", "", "has no place in LAYERS"),
        ("games/x/a.py", "if TYPE_CHECKING:\n    import engine.game", "only engine.api"),
        ("games/x/a.py", "import importlib", "imports by name"),
        ("games/x/a.py", "from engine.world.world import World", "only engine.api"),
        ("games/x/a.py", "import games.y.b", "must not import each other"),
        ("games/x/content/a.py", "", "never code"),
        ("games/x/a.py", "import engine.api", "from engine.api import"),
        ("games/x/a.py", "from random import choice", "differ on replay"),
        ("games/x/a.py", "world.serial += 1", "reaches past engine.api"),
        ("games/x/a.py", "who.parts[Wet] = Wet()", "reaches past engine.api"),
        ("games/x/a.py", "who._secret = 1", "reaches past engine.api"),
        ("engine/play/a.py", "import time", "differ on replay"),
        ("engine/simulation.py", "from datetime import datetime", "differ on replay"),
    ],
)
def test_violations_are_reported(tmp_path: Path, path: str, source: str, expected: str) -> None:
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text(source, "utf-8")
    assert any(expected in v for v in violations(tmp_path))


def test_a_type_may_be_named_from_above(tmp_path: Path) -> None:
    (tmp_path / "engine/world").mkdir(parents=True)
    source = (
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from engine.game import Game\n"
    )
    (tmp_path / "engine/world/a.py").write_text(source, "utf-8")
    assert violations(tmp_path) == []
