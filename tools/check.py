"""Every quick check at once: formatting, lint, types, boundaries and the fast tests."""

from __future__ import annotations

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from engine.game import installed_games

PYTHON = [sys.executable, "-m"]
CHECKS: dict[str, list[str]] = {
    "format": [*PYTHON, "ruff", "format", "--check", "."],
    "lint": [*PYTHON, "ruff", "check", "--output-format", "concise", "."],
    "types": [*PYTHON, "mypy"],
    "boundaries": [*PYTHON, "tools.boundaries"],
    "content": [
        *PYTHON,
        "engine.cli",
        "check",
        # By path, because a name could mean somebody's own copy.
        *(f"games/{name}" for name in installed_games()),
    ],
    "tests": [*PYTHON, "pytest", "-n", "6", "-m", "not slow and not browser", "--tb=short"],
}


def run(name: str) -> tuple[str, bool, float, str]:
    started = time.monotonic()
    done = subprocess.run(
        CHECKS[name], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    output = (done.stdout + done.stderr).strip()
    return name, done.returncode == 0, time.monotonic() - started, output


def main(names: list[str]) -> int:
    chosen = names or list(CHECKS)
    with ThreadPoolExecutor(len(chosen)) as pool:
        results = list(pool.map(run, chosen))
    for name, passed, seconds, output in results:
        last = output.splitlines()[-1] if output else ""
        print(f"{'PASS' if passed else 'FAIL'}  {name:<11} {seconds:5.1f}s  {last[:90]}")
    for name, passed, _, output in results:
        if not passed:
            print(f"\n--- {name} ---\n{output[-6000:]}")
    return int(not all(passed for _, passed, _, _ in results))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
