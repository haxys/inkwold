"""Bringing an installed Inkwold up to date, by running the installer of the newest release."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

from engine.worlds import version

RELEASES = "https://github.com/haxys/inkwold/releases"


class UpdateError(Exception):
    """Why it can't be updated, worded for the person who asked."""


def update() -> int:
    """Install the newest release, unless this is it. Returns the exit code."""
    if not (Path(sys.prefix) / "uv-receipt.toml").exists():
        raise UpdateError("This Inkwold runs from its source. Update it with “git pull”.")
    newest, own = latest(), version()
    if _parts(newest) <= _parts(own):
        print(f"Inkwold {own} is the newest there is.")
        return 0
    print(f"Updating Inkwold {own} to {newest}. Worlds and saves stay as they are.", flush=True)
    if sys.platform == "win32":
        _install_once_closed()
        print("It goes on in a new window.")
        return 0
    script = f"{releases()}/latest/download/install.sh"
    # Fetched whole before any of it runs.
    line = 'script=$(curl -LsSf "$1") && printf "%s\\n" "$script" | sh'
    code = subprocess.run(["sh", "-c", line, "sh", script], check=False).returncode
    if code == 0:
        print("Worlds that are open go on as they were until you stop and start them.")
    return code


def releases() -> str:
    """Where releases are. Somebody with a version of their own can keep theirs elsewhere."""
    place = os.environ.get("INKWOLD_RELEASES", RELEASES).rstrip("/")
    if not re.fullmatch(r"https?://[\w.:/-]+", place):
        raise UpdateError("INKWOLD_RELEASES should be the address of a page of releases.")
    return place


def latest() -> str:
    """The newest version, which the address of the newest release leads to."""
    try:
        with urllib.request.urlopen(f"{releases()}/latest", timeout=20) as page:
            found = re.search(r"/tag/v(\d+(?:\.\d+)*)$", page.url)
    except OSError as error:
        raise UpdateError(f"The newest version couldn't be looked up: {error}") from None
    if not found:
        raise UpdateError(f"No release was found at {releases()}.")
    return found[1]


def _parts(number: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", number))


def _install_once_closed() -> None:
    """Windows won't replace a program that is running, so another does it once this has gone."""
    script = f"""
        $host.UI.RawUI.WindowTitle = 'Updating Inkwold'
        Get-Process -Id {os.getpid()}, {os.getppid()} -ErrorAction SilentlyContinue |
            Where-Object {{ $_.Id -eq {os.getpid()} -or $_.Name -eq 'inkwold' }} |
            Wait-Process -Timeout 60 -ErrorAction SilentlyContinue
        try {{
            Invoke-RestMethod '{releases()}/latest/download/install.ps1' | Invoke-Expression
            Write-Host ''
            Write-Host 'This window closes by itself.'
            Start-Sleep -Seconds 8
        }} catch {{
            Write-Host $_
            Read-Host 'Press Enter to close this window'
        }}
    """
    words = ["powershell", "-NoProfile", "-ExecutionPolicy", "ByPass", "-Command", script]
    subprocess.Popen(words, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
