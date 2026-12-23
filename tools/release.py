"""Build what a release holds: the package, its pinned dependencies and the two installers.

``uv run python -m tools.release owner/repo`` fills ``dist/``. It publishes nothing.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
UV = "0.14.0"
"""The version fetched for people who have no uv."""


def _uv(*words: str) -> str:
    done = subprocess.run(["uv", *words], cwd=ROOT, capture_output=True, text=True, check=False)
    if done.returncode:
        raise SystemExit(done.stderr)
    return done.stdout


def build(out: Path, latest: str, versioned: str) -> list[Path]:
    """Fill ``out``. Both addresses are of folders: the newest release's, and this one's.

    ``{version}`` in the second becomes this version. An installer fetches only from its own
    release, so what it installs is what it was tested with.
    """
    shutil.rmtree(out, ignore_errors=True)
    _uv("build", "--wheel", "--quiet", "--out-dir", str(out))
    (out / ".gitignore").unlink(missing_ok=True)
    (wheel,) = out.glob("*.whl")
    version = wheel.name.split("-")[1]
    pins = _uv("export", "--locked", "--no-dev", "--no-emit-project", "--no-hashes", "--quiet")
    (out / "constraints.txt").write_text(pins, "utf-8", newline="\n")
    values = {
        "LATEST": latest,
        "FROM": versioned.format(version=version),
        "WHEEL": wheel.name,
        "VERSION": version,
        "UV": UV,
    }
    for source in sorted((ROOT / "install").iterdir()):
        text = source.read_text("utf-8")
        for key, value in values.items():
            text = text.replace(f"@{key}@", value)
        (out / source.name).write_text(text, "utf-8", newline="\n")
    return sorted(out.iterdir())


def main() -> int:
    parser = argparse.ArgumentParser(prog="tools.release", description=__doc__)
    parser.add_argument("repo", help="where it will be published on GitHub, as owner/repo")
    parser.add_argument("--tag", default="", help="refuse unless this is the version's tag")
    args = parser.parse_args()
    releases = f"https://github.com/{args.repo}/releases"
    made = build(ROOT / "dist", f"{releases}/latest/download", f"{releases}/download/v{{version}}")
    version = next(p for p in made if p.suffix == ".whl").name.split("-")[1]
    if args.tag and args.tag != f"v{version}":
        raise SystemExit(f"The tag is {args.tag}, and pyproject.toml says {version}.")
    for path in made:
        print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
