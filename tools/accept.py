"""The definition of done, checked: ``./accept``.

Each check prints PASS or FAIL with what it saw. ``./accept --load`` adds the 30-minute load run,
which otherwise is a one-minute sample beside the recorded result of the last full one. Load is
measured in two games, one after the other, so the full run takes over an hour.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import psutil
from websockets.asyncio.client import connect

from tools.load import STAGES, Stage, free_port

ROOT = Path(__file__).parent.parent
PYTHON = [sys.executable, "-m"]
PROMISED = {"room": 60, "npc": 25, "item": 60, "quest": 8}


@dataclass(frozen=True)
class Outcome:
    passed: bool
    evidence: str
    detail: str = ""


def shell(command: list[str], cwd: Path = ROOT, timeout: float = 900) -> tuple[bool, str]:
    clean = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    try:
        done = subprocess.run(
            command,
            cwd=cwd,
            env=clean,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"{' '.join(command)} took more than {timeout:.0f} s"
    return done.returncode == 0, (done.stdout + done.stderr).strip()


def pytest(*names: str, workers: int = 4) -> Outcome:
    command = [*PYTHON, "pytest", "-n", str(workers), "--tb=short", *names]
    passed, output = shell(command)
    counted = re.findall(r"\d+ (?:passed|failed|error|skipped)[^\n]*", output)
    summary = counted[-1] if counted else (output.splitlines() or ["no output"])[-1]
    skipped = "skipped" in summary
    return Outcome(passed and not skipped, summary, "" if passed else output[-5000:])


def together(*outcomes: Outcome) -> Outcome:
    return Outcome(
        all(o.passed for o in outcomes),
        "; ".join(o.evidence for o in outcomes),
        "\n".join(o.detail for o in outcomes if o.detail),
    )


# --- The eight ------------------------------------------------------------------------------


def quality() -> Outcome:
    """Formatting, linting, strict types, import boundaries, and every test there is."""
    passed, output = shell([*PYTHON, "tools.check", "format", "lint", "types", "boundaries"])
    names = [line.split()[1] for line in output.splitlines() if line.startswith("PASS")]
    static = Outcome(passed, f"{', '.join(names)} clean", "" if passed else output)
    return together(static, pytest("tests", workers=6))


def fresh_checkout() -> Outcome:
    """A copy with only what git would hold, installed and started as the README says."""
    readme = (ROOT / "README.md").read_text("utf-8")
    section = readme.partition("## Run it from the source")[2]
    match = re.search(r"```sh\n(.*?)```", section, re.S)
    if match is None:
        return Outcome(False, "the README has no commands to follow")
    *install, serve = [line.split() for line in match[1].splitlines() if line.strip()]
    _, listed = shell(["git", "ls-files", "-co", "--exclude-standard"])
    port = free_port()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        copy = Path(temporary) / "inkwold"
        for name in listed.splitlines():
            source = ROOT / name
            if source.is_file():
                (copy / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, copy / name)
        for command in install:
            worked, output = shell(command, copy)
            if not worked:
                return Outcome(False, f"{' '.join(command)} failed", output[-3000:])
        clean = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        clean["INKWOLD_HOME"] = temporary  # A name must not find somebody's own copy.
        # Only the ports differ from the README, so a server already running is left alone.
        process = subprocess.Popen(
            [*serve, "--port", str(port), "--telnet", "0"],
            cwd=copy,
            env=clean,
            stdout=subprocess.DEVNULL,
        )
        try:
            seen = asyncio.run(first_words(port))
        finally:
            family = psutil.Process(process.pid).children(recursive=True)
            for child in [*family, psutil.Process(process.pid)]:
                child.kill()
            process.wait()
    followed = ", ".join(f"“{' '.join(c)}”" for c in [*install, serve])
    if not seen:
        return Outcome(False, f"{followed}: nobody could join")
    return Outcome(True, f"{followed} worked; a new player joined and read “{seen[:60]}…”")


async def first_words(port: int, patience: float = 40) -> str:
    started = time.monotonic()
    while time.monotonic() - started < patience:
        try:
            async with connect(f"ws://127.0.0.1:{port}/play") as socket:
                await socket.send(json.dumps({"t": "start", "name": "Ada", "password": ""}))
                async with asyncio.timeout(10):
                    async for payload in socket:
                        for line in json.loads(payload).get("lines", ()):
                            words = "".join(span["v"] for span in line["spans"])
                            if len(words) > 40:
                                return words
        except OSError, TimeoutError:
            await asyncio.sleep(0.3)
    return ""


def flagship() -> Outcome:
    """The Long Ebb is as big as promised, and can be played through."""
    passed, output = shell([*PYTHON, "engine.cli", "check", "games/long_ebb"])
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (\w+)", output.splitlines()[-1])}
    enough = passed and all(counts.get(k, 0) >= n for k, n in PROMISED.items())
    size = ", ".join(f"{counts.get(k, 0)} {k}s (of {n})" for k, n in PROMISED.items())
    return together(
        Outcome(enough, size, "" if passed else output),
        pytest("tests/test_long_ebb_stories.py"),
    )


def second_game() -> Outcome:
    """The other games play from start to finish, and the engine holds nothing of any of them."""
    passed, output = shell([*PYTHON, "tools.boundaries"])
    cairnhold = sorted(str(p) for p in (ROOT / "tests").glob("test_cairnhold*.py"))
    apart = Outcome(passed, "the engine names no game" if passed else "layers leak", output)
    return together(
        apart,
        pytest("tests/test_dead_air.py"),
        pytest(*cairnhold),
    )


def made_in_play() -> Outcome:
    """A builder makes a quest in the game, another player finishes it, and it lasts."""
    return pytest("tests/test_acceptance.py", workers=1)


def replays() -> Outcome:
    """A session recorded from a real server ends in the same state when played back."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        passed, output = shell(
            [*PYTHON, "tools.record", str(Path(temporary) / "session.jsonl")], timeout=120
        )
    lines = output.splitlines() or ["no output"]
    return Outcome(passed, lines[0], "" if passed else output)


def load(full: bool) -> Outcome:
    """Two hundred players and five hundred NPCs inside the performance budget, in two games."""
    return together(*[_load(stage, full) for stage in STAGES.values()])


def _load(stage: Stage, full: bool) -> Outcome:
    command = [*PYTHON, "tools.load", "--game", stage.name, "--minutes", "30" if full else "1"]
    if full:
        command.append("--record")
    passed, output = shell(command, timeout=2700)
    evidence = f"{stage.title}: {output.splitlines()[0] if output else 'no output'}"
    if full:
        return Outcome(passed, evidence, "" if passed else output)
    record = ROOT / f"docs/{stage.page}.json"
    if not record.exists():
        return Outcome(False, f"{evidence}; no 30-minute run is recorded: ./accept --load")
    last = json.loads(record.read_text("utf-8"))
    long_enough = last["minutes"] >= 30 and not last["errors"]
    recorded = (
        f"the last {last['minutes']:g}-minute run, {last['when']}: p95 {last['p95']:.1f} ms, "
        f"{last['errors']} errors, memory {last['memory_start']:.0f} to {last['memory_end']:.0f} MB"
    )
    return Outcome(passed and long_enough, f"{evidence}; {recorded}", "" if passed else output)


def documentation() -> Outcome:
    """Everything is explained, and every example in the documentation runs."""
    return pytest("tests/test_docs.py")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--load", action="store_true", help="include the 30-minute load run")
    args = parser.parse_args()
    # Timings mean nothing while tests compete for the processor, so load runs by itself.
    apart: list[tuple[int, str, Callable[[], Outcome]]] = [
        (1, "Quality", quality),
        (2, "Fresh checkout", fresh_checkout),
        (3, "The Long Ebb", flagship),
        (4, "Dead Air", second_game),
        (5, "Made in play", made_in_play),
        (6, "Replay", replays),
        (8, "Documentation", documentation),
    ]
    started = time.monotonic()
    with ThreadPoolExecutor(2) as pool:
        waiting = [(n, title, pool.submit(check)) for n, title, check in apart]
        results = [(n, title, future.result()) for n, title, future in waiting]
    results.append((7, "Load", load(args.load)))
    for number, title, outcome in sorted(results, key=lambda r: r[0]):
        mark = "PASS" if outcome.passed else "FAIL"
        print(f"{mark}  {number}. {title}: {outcome.evidence}")
    failed = [r for r in results if not r[2].passed]
    for number, title, outcome in failed:
        print(f"\n--- {number}. {title} ---\n{outcome.detail or outcome.evidence}")
    minutes = (time.monotonic() - started) / 60
    verdict = f"{len(failed)} of 8 failed" if failed else "All 8 checks passed"
    print(f"\n{verdict} in {minutes:.1f} minutes.")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
