"""Many players at once against a real server: ``uv run python -m tools.load --minutes 30``.

The server runs in a process of its own, with a game and enough extra townsfolk to make
500. Players are WebSocket connections that walk, talk and look things up. Each timed line
carries a word of its own, so a reply is matched to the line that caused it and the time
includes the network, the parser, the world and everyone else's traffic.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
import uvicorn
from websockets.asyncio.client import ClientConnection, connect

from engine.server.host import Host, HostOptions
from engine.server.observe import configure_logging, percentile
from engine.server.web import create_app

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"


@dataclass(frozen=True)
class Stage:
    """A game to run it in."""

    title: str
    name: str
    door: tuple[str, str]
    """The file and line of the first room that the long street is joined on after."""
    room: str
    page: str
    asks: tuple[str, ...]
    """What players look up."""
    acts: tuple[str, ...] = ()
    """What else they get up to."""
    crowd: str = ""
    """What the page says that they did besides."""


STAGES = {
    "long_ebb": Stage(
        "The Long Ebb",
        "long_ebb",
        ("landing/rooms.yaml", "    down: {to: landing.roadhead, label: off the cart}\n"),
        "landing.tailgate",
        "performance",
        ("look", "inventory", "journal", "rumors", "who"),
    ),
    "cairnhold": Stage(
        "Cairnhold",
        "cairnhold",
        ("hold/rooms.yaml", "    up: hold.wall\n"),
        "hold.gatehouse",
        "performance-cairnhold",
        ("look", "inventory", "journal", "skills", "spells", "recipes", "wares", "who"),
        (
            "attack",
            "attack",
            "attack",
            "block",
            "dodge",
            "shove",
            "scorch",
            "mend",
            "sneak",
            "gather",
            "work",
            "accept",
            "make iron bar",
            "take all",
            "sell all pelts",
        ),
        " A quarter of what they typed was fighting, casting, gathering, making and trading.",
    ),
}

P95_MS, P99_MS = 50.0, 100.0
GROWTH = 0.10
"""How much memory may drift up over the measured part, as a share of where it started."""
JOIN_SECONDS = 15.0
PAUSE = 4.0
"""Average seconds between one player's lines. Quick for a person."""
CORRIDOR = 40


def crowd(folder: Path, count: int, stage: Stage) -> None:
    """Add a street and people who walk up and down it, meeting and getting hungry."""
    area = folder / "crowd"
    area.mkdir()
    (area / "area.yaml").write_text("crowd:\n  name: The Long Street\n", "utf-8")
    rooms: dict[str, Any] = {}
    for n in range(CORRIDOR):
        exits = {"west": f"crowd.s{n - 1}"} if n else {"up": stage.room}
        if n < CORRIDOR - 1:
            exits["east"] = f"crowd.s{n + 1}"
        rooms[f"s{n}"] = {"name": f"Long Street {n}", "description": "Doors.", "exits": exits}
    (area / "rooms.yaml").write_text(json.dumps(rooms), "utf-8")
    chance = random.Random(1)
    people = {
        f"p{n}": {
            "name": f"Passer {n}",
            "description": "In a hurry.",
            "home": f"crowd.s{chance.randrange(CORRIDOR)}",
            "routine": [
                {"from": f"{hour:02}:{chance.randrange(60):02}", "at": f"crowd.s{place}"}
                for hour in range(0, 24, 2)
                for place in [chance.randrange(CORRIDOR)]
            ],
            "needs": {
                "hunger": {"per_hour": 9, "go": f"crowd.s{chance.randrange(CORRIDOR)}"},
            },
        }
        for n in range(count)
    }
    (area / "npcs.yaml").write_text(json.dumps(people), "utf-8")
    file, door = stage.door
    first = folder / file
    before = first.read_text("utf-8")
    after = before.replace(door, f"{door}    street: crowd.s{CORRIDOR // 2}\n", 1)
    if after == before:
        raise SystemExit("The street could not be joined to the first room of the game.")
    first.write_text(after, "utf-8")


def serve(folder: Path, port: int, stage: Stage) -> None:
    build = importlib.import_module(f"games.{stage.name}").build
    configure_logging(folder / "server.log")
    host = Host(build(folder / "content"), HostOptions(folder / "var", max_players=2000))
    host.sign_in_limit.rate = host.sign_in_limit.burst = 1000.0  # They all share one address.
    host.lobby_each = 1000
    if host.problems:
        raise SystemExit("\n".join(map(str, host.problems[:5])))
    uvicorn.run(
        create_app(host),
        port=port,
        log_config=None,
        access_log=False,
        ws="websockets-sansio",
    )


@dataclass
class Measured:
    """What a run found, in milliseconds and megabytes."""

    when: str
    minutes: float
    players: int
    npcs: int
    lines: int = 0
    unanswered: int = 0
    dropped: int = 0
    errors: int = 0
    skipped: int = 0
    throttled: int = 0
    p50: float = 0.0
    p95: float = 0.0
    p99: float = 0.0
    worst: float = 0.0
    memory_start: float = 0.0
    memory_end: float = 0.0
    processor: float = 0.0
    hardware: str = ""
    memory: list[float] = field(default_factory=list)

    @property
    def growth(self) -> float:
        return (self.memory_end - self.memory_start) / max(1.0, self.memory_start)

    def failures(self) -> list[str]:
        checks = {
            f"p95 was {self.p95:.0f} ms, over {P95_MS:.0f}": self.p95 >= P95_MS,
            f"p99 was {self.p99:.0f} ms, over {P99_MS:.0f}": self.p99 >= P99_MS,
            f"{self.errors} errors were logged": self.errors > 0,
            f"{self.unanswered} lines had no answer": self.unanswered > 0,
            f"{self.dropped} connections dropped": self.dropped > 0,
            f"{self.skipped} ticks were skipped": self.skipped > 0,
            f"memory grew by {self.growth:.0%}": self.growth > GROWTH,
        }
        return [words for words, failed in checks.items() if failed]

    def summary(self) -> str:
        return (
            f"{self.players} players, {self.npcs} NPCs, {self.minutes:g} min, {self.lines} lines: "
            f"p50 {self.p50:.1f} ms, p95 {self.p95:.1f} ms, p99 {self.p99:.1f} ms, "
            f"worst {self.worst:.0f} ms, {self.errors} errors, "
            f"memory {self.memory_start:.0f} to {self.memory_end:.0f} MB"
        )


class Runner:
    """One player who never quite decides what to do."""

    def __init__(self, number: int, port: int, chance: random.Random, stage: Stage) -> None:
        self.stage = stage
        self.name = "Runner" + "".join(chr(97 + int(d)) for d in f"{number:03}")
        self.port, self.chance = port, chance
        self.exits: list[str] = []
        self.waiting: dict[str, float] = {}
        self.times: list[float] = []
        self.sent = 0
        self.dropped = False
        self.socket: ClientConnection

    async def run(self, delay: float, measure_from: float, until: float) -> None:
        await asyncio.sleep(delay)
        try:
            async with connect(f"ws://127.0.0.1:{self.port}/play", max_size=None) as self.socket:
                await self.send(t="start", name=self.name, password="")
                reader = asyncio.create_task(self.read())
                await self.play(measure_from, until)
                await asyncio.sleep(2)
                reader.cancel()
        except OSError, ConnectionError:
            self.dropped = True

    async def send(self, **message: Any) -> None:
        await self.socket.send(json.dumps(message))

    async def play(self, measure_from: float, until: float) -> None:
        while time.monotonic() < until and not self.dropped:
            await asyncio.sleep(self.chance.uniform(0.5, 1.5) * PAUSE)
            mark = f"zq{self.name[6:]}{self.sent}"
            self.sent += 1
            choice = self.chance.random()
            if self.stage.acts and choice < 0.25:
                line = self.chance.choice(self.stage.acts)
            elif choice < 0.35 and self.exits:
                line = self.chance.choice(self.exits)
            elif choice < 0.45:
                line = self.chance.choice(self.stage.asks)
            elif choice < 0.7:
                line = f"say {mark}"
            elif choice < 0.85:
                line = f"help {mark}"
            else:
                line = f"look at {mark}"
            if mark in line and time.monotonic() > measure_from:
                self.waiting[mark] = time.perf_counter()
            await self.send(t="line", text=line)

    async def read(self) -> None:
        try:
            async for payload in self.socket:
                now = time.perf_counter()
                for mark in [m for m in self.waiting if m in str(payload)]:
                    self.times.append(now - self.waiting.pop(mark))
                message = json.loads(payload)
                if message["t"] == "view" and "place" in message["parts"]:
                    self.exits = [x["way"] for x in message["parts"]["place"]["exits"]]
        except asyncio.CancelledError:
            raise
        self.dropped = True


def scrape(port: int) -> dict[str, float]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=10) as page:
        lines = page.read().decode().splitlines()
    return {k: float(v) for k, v in (x.rsplit(" ", 1) for x in lines if not x.startswith("#"))}


def free_port() -> int:
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def hardware() -> str:
    cores = f"{psutil.cpu_count(logical=False)} cores, {psutil.cpu_count()} threads"
    ram = f"{psutil.virtual_memory().total / 2**30:.0f} GB"
    name = platform.processor()
    if sys.platform == "win32":
        import winreg

        key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as entry:
            name = str(winreg.QueryValueEx(entry, "ProcessorNameString")[0]).strip()
    system = f"{platform.system()} {platform.release()}"
    return f"{name} ({cores}), {ram}, {system}, Python {platform.python_version()}"


async def measure(port: int, server: psutil.Process, args: argparse.Namespace) -> Measured:
    seconds = args.minutes * 60
    warm_up = JOIN_SECONDS + min(60.0, seconds * 0.15)
    began = time.monotonic()
    chance = random.Random(7)
    runners = [Runner(n, port, random.Random(n), STAGES[args.game]) for n in range(args.players)]
    until = began + warm_up + seconds
    tasks = [
        asyncio.create_task(r.run(chance.uniform(0, JOIN_SECONDS), began + warm_up, until))
        for r in runners
    ]
    result = Measured(datetime.now(UTC).date().isoformat(), args.minutes, args.players, args.npcs)
    await asyncio.sleep(warm_up)
    server.cpu_percent()
    every = max(1.0, seconds / 180)
    while time.monotonic() < until:
        result.memory.append(round(server.memory_info().rss / 2**20, 1))
        await asyncio.sleep(every)
    result.processor = round(server.cpu_percent(), 1)
    numbers = await asyncio.to_thread(scrape, port)
    if args.verbose:
        print("\n".join(f"{k} {v:g}" for k, v in numbers.items()))
    await asyncio.gather(*tasks)
    times = sorted(t * 1000 for r in runners for t in r.times)
    result.lines = sum(r.sent for r in runners)
    result.unanswered = sum(len(r.waiting) for r in runners)
    result.dropped = sum(r.dropped for r in runners)
    result.errors = int(numbers.get("inkwold_errors_total", 0))
    result.skipped = int(numbers.get("inkwold_ticks_skipped_total", 0))
    result.throttled = int(numbers.get("inkwold_throttled_total", 0))
    result.p50, result.p95, result.p99 = (round(percentile(times, p), 2) for p in (50, 95, 99))
    result.worst = round(times[-1], 1) if times else 0.0
    # Compare early and late stretches, not two moments, because memory breathes. Everything
    # with a fixed limit (scrollback, recent timings, memories) fills up in the first third.
    third = max(1, len(result.memory) // 3)
    tail = max(1, len(result.memory) // 6)
    result.memory_start = statistics.median(result.memory[third : third + tail] or [0])
    result.memory_end = statistics.median(result.memory[-tail:] or [0])
    result.hardware = hardware()
    return result


def run(args: argparse.Namespace) -> Measured:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary)
        shutil.copytree(ROOT / "games" / args.game / "content", folder / "content")
        crowd(folder / "content", max(0, args.npcs - 30), STAGES[args.game])
        port = free_port()
        command = [sys.executable, "-m", "tools.load", "--serve", str(folder), "--port", str(port)]
        command += ["--game", args.game]
        process = subprocess.Popen(command, cwd=ROOT)
        try:
            for _ in range(300):
                try:
                    scrape(port)
                    break
                except OSError:
                    if process.poll() is not None:
                        raise SystemExit("The server did not start.") from None
                    time.sleep(0.1)
            # On Windows a virtual environment's python starts the real one as a child.
            family = [psutil.Process(process.pid)]
            family += family[0].children(recursive=True)
            server = max(family, key=lambda p: p.memory_info().rss)
            result = asyncio.run(measure(port, server, args))
        finally:
            if process.poll() is None:
                for child in psutil.Process(process.pid).children(recursive=True):
                    child.terminate()
                process.terminate()
            process.wait()
        if result.errors:
            log = (folder / "server.log").read_text("utf-8").splitlines()
            print("\n".join([x for x in log if '"ERROR"' in x][:5]))
        return result


def page(result: Measured, stage: Stage) -> str:
    verdict = "It stayed inside the budget." if not result.failures() else "It was over budget: "
    rows = [
        ("Time to answer, middle", f"{result.p50:.1f} ms", ""),
        ("Time to answer, 95th percentile", f"{result.p95:.1f} ms", f"under {P95_MS:.0f} ms"),
        ("Time to answer, 99th percentile", f"{result.p99:.1f} ms", f"under {P99_MS:.0f} ms"),
        ("Slowest single answer", f"{result.worst:.0f} ms", ""),
        ("Errors", str(result.errors), "0"),
        ("Lines without an answer", str(result.unanswered), "0"),
        ("Dropped connections", str(result.dropped), "0"),
        (
            "Server memory, after settling and at the end",
            f"{result.memory_start:.0f} MB, {result.memory_end:.0f} MB",
            f"no more than {GROWTH:.0%} growth",
        ),
        ("Processor, of one core", f"{result.processor:.0f}%", ""),
    ]
    table = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in rows)
    return f"""# Performance of {stage.title}

<!-- Written by `uv run python -m tools.load --record`. -->

The budget is {result.players} players and {result.npcs} NPCs in one world. This run was on
{result.when}, for {result.minutes:g} minutes.
{verdict}{"; ".join(result.failures())}

| Measured | Result | Budget |
| --- | --- | --- |
{table}

**Hardware.** {result.hardware}. The players ran on the same machine.

**What they did.** Each player sent a line about every {PAUSE:.0f} seconds, {result.lines} in all:
walking, talking, looking and asking for help. Times are from sending a line to receiving its
own answer over a WebSocket. The world was {stage.title} with a long street added, full of people
with routines and needs who are always walking somewhere.{stage.crowd}

**What it doesn't show.** Real networks, thousands of players, or everyone standing in one room.
When a hundred people share a room every sentence is sent a hundred times, and that is what
will run out first.

Run it again with `uv run python -m tools.load --minutes 30 --game {stage.name} --record`.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=1.0)
    parser.add_argument("--players", type=int, default=200)
    parser.add_argument("--npcs", type=int, default=500)
    parser.add_argument("--record", action="store_true", help="write the result in docs")
    parser.add_argument("--game", choices=sorted(STAGES), default="long_ebb")
    parser.add_argument("--verbose", action="store_true", help="show the server's own timings")
    parser.add_argument("--profile", type=Path, help="write a profile of the server here")
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        if args.profile:
            import cProfile

            with cProfile.Profile() as profile:
                serve(args.serve, args.port, STAGES[args.game])
            profile.dump_stats(args.profile)
        else:
            serve(args.serve, args.port, STAGES[args.game])
        return 0
    result = run(args)
    print(result.summary())
    for failure in result.failures():
        print(f"  over budget: {failure}")
    if args.record:
        stage = STAGES[args.game]
        (DOCS / f"{stage.page}.md").write_text(page(result, stage), "utf-8", newline="\n")
        numbers = json.dumps(asdict(result), indent=1) + "\n"
        (DOCS / f"{stage.page}.json").write_text(numbers, "utf-8", newline="\n")
    return int(bool(result.failures()))


if __name__ == "__main__":
    raise SystemExit(main())
