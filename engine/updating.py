"""Bringing an installed Inkwold up to date, from its releases or from a branch.

Releases are what has been tested. A branch is for whoever wants to try what comes next. Once
somebody has named one with ``--from``, every update follows it until they name something else.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from engine.worlds import home, version

HOME = "https://github.com/haxys/inkwold"
# Only plain letters, so that an address can be put in a script as it is.
ADDRESS = re.compile(
    r"(?P<repo>(?:https://|http://(?:127\.0\.0\.1|localhost)(?=[:/]))[\w.:-]+(?:/[\w.-]+){2}?)"
    r"/?(?:@(?P<branch>\w[\w./-]*))?"
)
PYTHON = "3.15"


class UpdateError(Exception):
    """Why it can't be updated, worded for the person who asked."""


@dataclass(frozen=True)
class Source:
    """Where updates come from: a repository's releases, or one of its branches."""

    repo: str
    branch: str = ""

    @classmethod
    def read(cls, words: str) -> Source:
        found = ADDRESS.fullmatch(words.strip())
        if not found:
            raise UpdateError(
                f"{words} is not an address to update from. Give a repository, such as {HOME}, "
                f"and a branch if you want one, such as {HOME}@dev."
            )
        return cls(found["repo"].removesuffix(".git"), found["branch"] or "")

    def __str__(self) -> str:
        return f"{self.repo}@{self.branch}" if self.branch else self.repo


def update(place: str = "") -> int:
    """Install the newest there is, and remember where from. Returns the exit code."""
    if not (Path(sys.prefix) / "uv-receipt.toml").exists():
        raise UpdateError("This Inkwold runs from its source. Update it with “git pull”.")
    source = Source.read(place) if place else remembered()
    code = _follow_branch(source) if source.branch else _follow_releases(source)
    if place and code == 0:
        _remember(source)
        kept = f"the branch {source.branch}" if source.branch else "the releases"
        print(f"From now on, “inkwold update” follows {kept} at {source.repo}.")
    return code


def _follow_releases(source: Source) -> int:
    newest, own = latest(source), version()
    if installed_from().startswith(f"{source.repo}/releases/") and _parts(newest) <= _parts(own):
        print(f"Inkwold {own} is the newest release.")
        return 0
    print(f"Updating Inkwold {own} to {newest}. Worlds and saves stay as they are.", flush=True)
    scripts = f"{source.repo}/releases/latest/download"
    if sys.platform == "win32":
        return _once_closed(f"Invoke-RestMethod '{scripts}/install.ps1' | Invoke-Expression")
    # Fetched whole before any of it runs.
    line = 'script=$(curl -LsSf "$1") && printf "%s\\n" "$script" | sh'
    return _run(["sh", "-c", line, "sh", f"{scripts}/install.sh"])


def _follow_branch(source: Source) -> int:
    commit = newest_commit(source)
    package = f"{source.repo}/archive/{commit}.zip"
    if installed_from() == package:
        print(f"This is the newest of {source.branch} already.")
        return 0
    print(
        f"Updating Inkwold to {commit[:7]}, the newest of {source.branch}. Worlds and saves stay "
        "as they are, but a branch may hold work that isn't finished.",
        flush=True,
    )
    pins = home() / "constraints.txt"
    pins.parent.mkdir(parents=True, exist_ok=True)
    pins.write_text(pinned(_fetch(f"{source.repo}/raw/{commit}/uv.lock")), "utf-8")
    words = [_uv(), "tool", "install", "--quiet", "--force", "--no-config", "--python", PYTHON]
    words += ["--constraints", str(pins), f"inkwold @ {package}"]
    if sys.platform == "win32":
        quoted = " ".join("'" + word.replace("'", "''") + "'" for word in words)
        return _once_closed(
            f"& {quoted}\nif ($LASTEXITCODE -ne 0) {{ throw 'Inkwold was not updated.' }}\n"
            "Write-Host 'Inkwold is up to date.'"
        )
    return _run(words)


# --- Finding out ----------------------------------------------------------------------------------


def latest(source: Source) -> str:
    """The newest version released, which the address of the newest release leads to."""
    with _open(f"{source.repo}/releases/latest") as page:
        found = re.search(r"/tag/v(\d+(?:\.\d+)*)$", page.url)
    if not found:
        raise UpdateError(f"Nothing has been released at {source.repo}.")
    return found[1]


def newest_commit(source: Source) -> str:
    """The commit that a branch is at, asked for as Git asks."""
    listed = _fetch(f"{source.repo}.git/info/refs?service=git-upload-pack")
    found = re.search(rf"([0-9a-f]{{40}}) refs/heads/{re.escape(source.branch)}\n", listed)
    if not found:
        raise UpdateError(
            f"There is no branch called {source.branch} at {source.repo}. "
            f"To go back to releases: inkwold update --from {source.repo}"
        )
    return found[1]


def installed_from() -> str:
    """The address that this Inkwold was installed from, as its installer noted it."""
    try:
        noted = distribution("inkwold").read_text("direct_url.json")
        return str(json.loads(noted or "{}").get("url", ""))
    except PackageNotFoundError, ValueError, AttributeError:
        return ""


def pinned(lock: str) -> str:
    """The versions in a lock file, so that a branch gets what it was tested with."""
    packages = tomllib.loads(lock)["package"]
    return "".join(
        f"{package['name']}=={package['version']}\n"
        for package in packages
        if "registry" in package.get("source", {})
    )


def remembered() -> Source:
    try:
        return Source.read(_note().read_text("utf-8"))
    except OSError, UpdateError:
        return Source(HOME)


def _remember(source: Source) -> None:
    _note().parent.mkdir(parents=True, exist_ok=True)
    _note().write_text(f"{source}\n", "utf-8")


def _note() -> Path:
    return home() / "updates-from.txt"


def _open(address: str):  # type: ignore[no-untyped-def]  # noqa: ANN202
    try:
        return urllib.request.urlopen(address, timeout=20)
    except OSError as error:
        raise UpdateError(f"{address} couldn't be read: {error}") from None


def _fetch(address: str) -> str:
    with _open(address) as page:
        return str(page.read().decode("utf-8", "replace"))


def _parts(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", number))


# --- Installing -----------------------------------------------------------------------------------


def _uv() -> str:
    usual = Path.home() / ".local/bin" / ("uv.exe" if sys.platform == "win32" else "uv")
    found = shutil.which("uv") or (str(usual) if usual.exists() else "")
    if not found:
        raise UpdateError("uv is missing. See https://docs.astral.sh/uv, then try again.")
    return found


def _run(words: list[str]) -> int:
    code = subprocess.run(words, check=False).returncode
    if code == 0:
        print("Worlds that are open go on as they were until you stop and start them.")
    return code


def _once_closed(action: str) -> int:
    """Windows won't replace a program that is running, so another does it once this has gone."""
    script = f"""
        $host.UI.RawUI.WindowTitle = 'Updating Inkwold'
        Get-Process -Id {os.getpid()}, {os.getppid()} -ErrorAction SilentlyContinue |
            Where-Object {{ $_.Id -eq {os.getpid()} -or $_.Name -eq 'inkwold' }} |
            Wait-Process -Timeout 60 -ErrorAction SilentlyContinue
        try {{
            $place = '{sys.prefix.replace("'", "''")}\\'
            $open = Get-Process | Where-Object {{
                $_.Path -and $_.Path.StartsWith($place, 'OrdinalIgnoreCase')
            }}
            if ($open) {{ throw 'A world is open. Stop it with Ctrl+C, then update again.' }}
            {action}
            Write-Host ''
            Write-Host 'This window closes by itself.'
            Start-Sleep -Seconds 8
        }} catch {{
            Write-Host $_
            Read-Host 'Inkwold was not updated. Press Enter to close this window'
        }}
    """
    words = ["powershell", "-NoProfile", "-ExecutionPolicy", "ByPass", "-Command", script]
    subprocess.Popen(words, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
    print("It goes on in a new window.")
    return 0
