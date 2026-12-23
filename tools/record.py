"""Record two people playing on a real server, then replay it in a new process.

``uv run python -m tools.record session.jsonl``
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path

from engine.game import load_game
from engine.replay import Recorder
from tests.servers import Player, service

ADA = """take crate; down; south; talk to oda; 1; look; talk to oda; 1; ask oda about the tide;
south; wares; look; east; buy bread; wares; west; west; south; recall; recall 1; rumors; north;
ask hob about rumors; journal; time; inventory; travel to weighhouse; compact; who"""
BO = """down; west; watch; east; south; say has anyone seen Ada?; south; look; west; south; recall;
say it keeps what we say; recall; north; talk to hob; 1; east; east; buy bread; give bread to Ada;
drop bread; emote waits; go nowhere; blorp the fnord; help tide; travel to roadhead; journal"""


async def play(path: Path) -> None:
    # Forty minutes of the world pass each second, so its people are busy the whole time.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        async with service(Path(folder), load_game("long_ebb"), 40, Recorder(path)) as world:
            ada, bo = await world.join("Ada"), await world.join("Bo")
            await asyncio.gather(act(ada, ADA), act(bo, BO))


async def act(player: Player, script: str) -> None:
    for line in script.replace("\n", " ").split(";"):
        await player.send(t="line", text=line.strip())
        await asyncio.sleep(0.2)


def main() -> int:
    path = Path(sys.argv[1])
    asyncio.run(play(path))
    command = [sys.executable, "-m", "engine.cli", "replay", str(path)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    print((done.stdout + done.stderr).strip())
    return done.returncode


if __name__ == "__main__":
    raise SystemExit(main())
