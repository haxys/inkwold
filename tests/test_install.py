"""The installer for this computer, run for real into an empty folder. It needs the internet."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
import pytest

from tools.load import free_port
from tools.release import ROOT, build

pytestmark = pytest.mark.slow
WINDOWS = sys.platform == "win32"


REPO, COMMIT = "/who/inkwold", "c" * 40


class Quiet(SimpleHTTPRequestHandler):
    """Answers as GitHub does, with a release newer than any there is, and a branch called dev."""

    def do_GET(self) -> None:
        self.path = self.path.removeprefix(REPO)
        if self.path == "/releases/latest":
            self.send_response(302)
            self.send_header("Location", f"{REPO}/releases/tag/v999.0")
            self.end_headers()
        elif self.path.startswith("/releases/tag/"):
            self._say(b"")
        elif self.path.startswith(".git/info/refs"):
            self._say(f"003c{COMMIT} refs/heads/dev\n0000".encode())
        else:
            self.path = "/" + self.path.rsplit("/", 1)[-1]
            super().do_GET()

    def _say(self, words: bytes) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(words)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="module")
def release(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A release served from this machine, as GitHub would serve it."""
    out = tmp_path_factory.mktemp("release") / "dist"
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(out)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    repo = f"http://127.0.0.1:{server.server_port}{REPO}"
    build(out, f"{repo}/releases/latest/download", f"{repo}/releases/download/v{{version}}")
    (out / "repo").write_text(repo, "utf-8")
    # The branch, as GitHub packs it: everything is in one folder.
    with zipfile.ZipFile(out / f"{COMMIT}.zip", "w") as pack:
        listed = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        )
        for name in listed.stdout.splitlines():
            pack.write(ROOT / name, f"inkwold-{COMMIT}/{name}")
    shutil.copy(ROOT / "uv.lock", out / "uv.lock")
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
    repo = (release / "repo").read_text("utf-8")
    noted = "inkwold-*.dist-info/direct_url.json"

    def updated(*words: str, comes_from: str) -> str:
        said = run([command, "update", *words], surroundings, tmp_path)
        until = time.monotonic() + 150  # On Windows it goes on after the command has ended.
        while time.monotonic() < until:
            time.sleep(1)
            for note in Path(surroundings["UV_TOOL_DIR"]).rglob(noted):
                if comes_from in note.read_text("utf-8"):
                    time.sleep(5 if WINDOWS else 0)
                    assert "cairnhold" in run([command, "worlds"], surroundings, tmp_path)
                    return said
        raise AssertionError(f"not updated from {comes_from}: {said}")

    said = updated("--from", f"{repo}@dev", comes_from=f"/archive/{COMMIT}.zip")
    assert "follows the branch dev" in said
    assert "newest of dev already" in run([command, "update"], surroundings, tmp_path)
    assert "to 999.0" in updated("--from", repo, comes_from="/releases/download/")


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
