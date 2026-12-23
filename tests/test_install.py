"""The installer for this computer, run for real into an empty folder. It needs the internet."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
import pytest

from tools.load import free_port
from tools.release import build

pytestmark = pytest.mark.slow
WINDOWS = sys.platform == "win32"


class Quiet(SimpleHTTPRequestHandler):
    """Answers as the releases page does, with a version newer than any there is."""

    def do_GET(self) -> None:
        if self.path == "/latest":
            self.send_response(302)
            self.send_header("Location", "/tag/v999.0")
            self.end_headers()
        elif self.path.startswith("/tag/"):
            self.send_response(200)
            self.end_headers()
        else:
            self.path = self.path.removeprefix("/latest/download")
            super().do_GET()

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="module")
def release(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A release served from this machine, as GitHub would serve it."""
    out = tmp_path_factory.mktemp("release") / "dist"
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(out)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    build(out, address, address)
    (out / "address").write_text(address, "utf-8")
    yield out
    server.shutdown()


@pytest.fixture(scope="module")
def surroundings(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """An environment in which nothing is written outside a temporary folder."""
    base = tmp_path_factory.mktemp("person")
    kept = {k: v for k, v in os.environ.items() if k not in {"VIRTUAL_ENV", "PYTHONPATH"}}
    return {
        **kept,
        "UV_TOOL_DIR": str(base / "tools"),
        "UV_TOOL_BIN_DIR": str(base / "bin"),
        "INKWOLD_HOME": str(base / "home"),
        # With the folder on the path already, the installer leaves this computer's own path alone.
        "PATH": f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "PYTHONIOENCODING": "utf-8",
    }


def run(words: list[str], surroundings: dict[str, str], where: Path) -> str:
    done = subprocess.run(
        words, env=surroundings, cwd=where, capture_output=True, text=True, encoding="utf-8"
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


def install(release: Path, surroundings: dict[str, str], where: Path) -> str:
    if WINDOWS:
        script = f"Get-Content -Raw '{release / 'install.ps1'}' | Invoke-Expression"
        words = ["powershell", "-NoProfile", "-ExecutionPolicy", "ByPass", "-Command", script]
    else:
        words = ["sh", str(release / "install.sh")]
    return run(words, surroundings, where)


@pytest.mark.skipif(WINDOWS, reason="install.sh is for the others")
def test_it_says_so_when_uv_cannot_be_fetched(release: Path, tmp_path: Path) -> None:
    curl = tmp_path / "curl"
    curl.write_text("#!/bin/sh\necho 'curl: (22) 403' >&2\nexit 22\n", "utf-8")
    curl.chmod(0o755)
    bare = {"PATH": f"{tmp_path}:/usr/bin:/bin", "HOME": str(tmp_path)}
    words = ["sh", str(release / "install.sh")]
    done = subprocess.run(words, env=bare, capture_output=True, text=True, check=False)
    assert done.returncode == 1
    assert "uv could not be installed" in done.stderr


def test_it_installs_makes_worlds_updates_and_leaves(
    release: Path, surroundings: dict[str, str], tmp_path: Path
) -> None:
    assert "is installed" in install(release, surroundings, tmp_path)
    command = str(Path(surroundings["UV_TOOL_BIN_DIR"]) / ("inkwold.exe" if WINDOWS else "inkwold"))
    assert "cairnhold" in run([command, "worlds"], surroundings, tmp_path)
    run([command, "init", "Lyrica Online"], surroundings, tmp_path)
    run([command, "clone", "cairnhold", "my valley"], surroundings, tmp_path)
    run([command, "check", "lyrica_online", "my_valley"], surroundings, tmp_path)

    assert "is installed" in install(release, surroundings, tmp_path)
    run([command, "check", "lyrica_online"], surroundings, tmp_path)

    run(["uv", "tool", "uninstall", "inkwold"], surroundings, tmp_path)
    assert not Path(command).exists()
    assert (tmp_path / "my_valley/content").is_dir()


def test_it_updates_itself(release: Path, surroundings: dict[str, str], tmp_path: Path) -> None:
    install(release, surroundings, tmp_path)
    command = str(Path(surroundings["UV_TOOL_BIN_DIR"]) / ("inkwold.exe" if WINDOWS else "inkwold"))
    old = next(Path(surroundings["UV_TOOL_DIR"]).rglob("engine/updating.py"))
    text = old.read_text("utf-8")
    old.write_text(f"{text}\n# From before the update.\n", "utf-8")
    address = (release / "address").read_text("utf-8")
    said = run([command, "update"], {**surroundings, "INKWOLD_RELEASES": address}, tmp_path)
    assert "to 999.0" in said
    until = time.monotonic() + 120
    while not old.exists() or old.read_text("utf-8") != text:
        assert time.monotonic() < until, "nothing was updated"
        time.sleep(0.5)
    while True:  # On Windows the installer may still be finishing.
        try:
            assert "cairnhold" in run([command, "worlds"], surroundings, tmp_path)
            break
        except AssertionError, OSError:
            assert time.monotonic() < until
            time.sleep(1)


@pytest.mark.skipif(not WINDOWS, reason="only Windows holds on to a program that is running")
def test_an_update_waits_for_an_open_world(
    release: Path, surroundings: dict[str, str], tmp_path: Path
) -> None:
    install(release, surroundings, tmp_path)
    command = str(Path(surroundings["UV_TOOL_BIN_DIR"]) / "inkwold.exe")
    serve = [command, "serve", "dead_air", "--port", str(free_port()), "--telnet", "0"]
    process = subprocess.Popen(serve, env=surroundings, cwd=tmp_path, stdout=subprocess.PIPE)
    try:
        assert process.stdout
        process.stdout.readline()  # It says that it is open once it is.
        with pytest.raises(AssertionError, match="A world is open"):
            install(release, surroundings, tmp_path)
    finally:
        for child in psutil.Process(process.pid).children(recursive=True):
            child.kill()
        process.kill()
        process.wait()
    assert "cairnhold" in run([command, "worlds"], surroundings, tmp_path)
