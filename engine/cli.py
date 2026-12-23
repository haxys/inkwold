"""The ``inkwold`` command."""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
import time
from pathlib import Path

import uvicorn

from engine.content.definitions import Area
from engine.content.files import load
from engine.playthrough import NAME, play
from engine.server.accounts import unknown_role
from engine.server.host import Host, HostOptions
from engine.server.observe import configure_logging
from engine.server.telnet import start_terminal
from engine.server.web import create_app
from engine.store import Store
from engine.updating import UpdateError, update
from engine.worlds import (
    World,
    WorldError,
    clone,
    create,
    examples,
    find,
    outgrown,
    remember,
    version,
    yours,
)
from engine.worlds import load as open_world


def _serve(args: argparse.Namespace) -> int:
    world = find(args.world)
    args.data = args.data or world.data
    file = None if args.log == "-" else Path(args.log or args.data / f"{world.name}.log")
    configure_logging(file)
    for port in filter(None, (args.port, args.telnet)):
        if taken(args.host, port):
            option = "--port" if port == args.port else "--telnet"
            print(f"Port {port} is in use by another program. Choose another with {option}.")
            return 1
    remember(world)
    try:
        asyncio.run(_run(args, world))
    except KeyboardInterrupt:
        return 0
    except (Exception, SystemExit) as error:
        logging.getLogger("inkwold").exception("the server could not go on")
        reason = str(error) if isinstance(error, SystemExit) else repr(error)
        print(
            f"The server stopped: {reason.rstrip('.')}. "
            + (f"Details are in {file}." if file else "")
        )
        return 1
    return 0


def taken(host: str, port: int) -> bool:
    """Whether another program is listening there."""
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as probe:
        # Elsewhere than on Windows, a port someone was just connected to is held for a minute more.
        # The server may have it by then, so it is not taken. On Windows this would share it.
        if sys.platform != "win32":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return True
    return False


async def _run(args: argparse.Namespace, world: World) -> None:
    from engine.replay import Recorder

    recorder = Recorder(args.record) if args.record else None
    options = HostOptions(
        args.data, args.seed, args.speed, max_players=args.max_players, locked=world.locked
    )
    host = Host(open_world(world), options, recorder)
    config = uvicorn.Config(
        create_app(host),
        host=args.host,
        port=args.port,
        log_config=None,
        access_log=False,
        ws_max_size=256_000,
        ws="websockets-sansio",
        server_header=False,
    )
    server = uvicorn.Server(config)
    terminal = await start_terminal(host, args.host, args.telnet) if args.telnet else None
    greeting = asyncio.create_task(_greet(server, host.game.title, args, world))
    try:
        await server.serve()
    except SystemExit:
        raise SystemExit(host.failure or "the web server could not start") from None
    finally:
        greeting.cancel()
        if terminal:
            terminal.close()


async def _greet(
    server: uvicorn.Server, title: str, args: argparse.Namespace, world: World
) -> None:
    """Say the game is open only once it is."""
    while not server.started:
        await asyncio.sleep(0.05)
    print(f"{title} is open at http://{args.host}:{args.port}")
    if args.telnet:
        print(f"Plain terminals: telnet {args.host} {args.telnet}")
    print(f"This is {_whose(world)}. It is saved in {args.data.resolve()}")
    if warning := outgrown(world):
        print(warning)
    print("Press Ctrl+C to stop.", flush=True)


def _whose(world: World) -> str:
    return "the example that comes with Inkwold" if world.example else f"the world in {world.path}"


def _check(args: argparse.Namespace) -> int:
    failed = False
    for world in [find(name) for name in args.worlds] or _here_or_all():
        game = open_world(world)
        content, faults = load(game.roots, game.types, game.rules)
        problems = [str(p) for p in (*faults, *game.faults(content))]
        script = world.path / NAME
        if script.is_file() and not problems:
            problems = play(script, game, content)
        for line in filter(None, (*problems, outgrown(world))):
            print(line)
        failed = failed or bool(problems)
        counts: dict[str, int] = {}
        for kind, _ in content.entries:
            counts[kind] = counts.get(kind, 0) + 1
        print(f"{world.name}: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    return int(failed)


def _here_or_all() -> list[World]:
    try:
        return [find()]
    except WorldError:
        return [*yours(), *examples()]


def _role(args: argparse.Namespace) -> int:
    world = find(args.world)
    game = open_world(world)
    content, _ = load(game.roots, game.types, game.rules)
    wrong = unknown_role(args.role, content.all(Area))
    if wrong:
        print(wrong)
        return 1
    store = Store((args.data or world.data) / f"{world.name}.db")
    account = store.account(args.name)
    if account is None:
        print(f"There is no account called {args.name}. Join the game once first.")
        return 1
    account.grants = sorted({*account.grants, args.role})
    store.save_account(account, time.time())
    store.audit(time.time(), "command line", "grant", f"{account.display} {args.role}")
    store.close()
    print(f"{account.display} now has: {', '.join(account.grants)}. They get it on connecting.")
    return 0


def _replay(args: argparse.Namespace) -> int:
    from engine.replay import replay

    try:
        outcome = replay(args.file, find=lambda name: open_world(find(name)))
    except (OSError, ValueError) as error:
        print(error)
        return 1
    if not outcome.expected:
        print(
            f"Replayed {outcome.inputs} inputs to tick {outcome.tick}. The recording stops there, "
            "as it does after a crash, so there is no end state to compare."
        )
        return 0
    verdict = "identical" if outcome.identical else "DIFFERENT"
    print(f"Replayed {outcome.inputs} inputs to tick {outcome.tick}: final state is {verdict}.")
    print(f"recorded {outcome.expected}\nreplayed {outcome.digest}")
    if outcome.differs:
        more = f" and {len(outcome.differs) - 8} more" if len(outcome.differs) > 8 else ""
        print(f"These came out differently: {', '.join(outcome.differs[:8])}{more}.")
        print("Look for a rule that uses random or the clock, or changes things while looking.")
    return int(not outcome.identical)


def _worlds(args: argparse.Namespace) -> int:
    if mine := yours():
        print("Yours:")
        for world in mine:
            print(f"  {world.name}: {world.path}")
        print()
    print("Examples. Play one with “inkwold serve”, or make it yours with “inkwold clone”:")
    for world in examples():
        game = open_world(world)
        print(f"  {world.name}: {game.title}. {game.settings.tagline}")
    return 0


def _init(args: argparse.Namespace) -> int:
    return _made(create(args.name), "Its places, people and things are in content/.")


def _clone(args: argparse.Namespace) -> int:
    source = find(args.world)
    return _made(clone(source, args.name), f"It is a copy of {source.name}, and all yours.")


def _made(world: World, words: str) -> int:
    print(f"Made {world.path}")
    print(f"{words} README.md there says what is what.")
    print(f"\nOpen it:  inkwold serve {world.name}")
    return 0


WHICH = "a world's name, or the path to its folder; left out, the one you are in"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inkwold", description="Run and look after text worlds.")
    parser.add_argument("--data", type=Path, help="folder for saved state and logs")
    parser.add_argument("--version", action="version", version=f"Inkwold {version()}")
    commands = parser.add_subparsers(required=True)
    serve = commands.add_parser("serve", help="open a world to players")
    serve.add_argument("world", nargs="?", default="", help=WHICH)
    serve.add_argument("--host", default="127.0.0.1", help="address to listen on")
    serve.add_argument("--port", type=int, default=8000, help="web port")
    serve.add_argument("--telnet", type=int, default=4000, help="terminal port; 0 turns it off")
    serve.add_argument("--seed", type=int, default=1, help="random seed for a new world")
    serve.add_argument("--speed", type=float, default=1.0, help="run the clock faster or slower")
    serve.add_argument("--max-players", type=int, default=500)
    serve.add_argument("--record", type=Path, help="record every input to this file for replay")
    serve.add_argument("--log", help="log file, or - for the terminal")
    serve.set_defaults(run=_serve)
    check = commands.add_parser("check", help="validate content files")
    check.add_argument("worlds", nargs="*", help=WHICH)
    check.set_defaults(run=_check)
    role = commands.add_parser("grant", help="give an account a role, such as admin")
    role.add_argument("world", help=WHICH)
    role.add_argument("name")
    role.add_argument("role")
    role.set_defaults(run=_role)
    replay = commands.add_parser("replay", help="replay a recording and compare the end state")
    replay.add_argument("file", type=Path)
    replay.set_defaults(run=_replay)
    init = commands.add_parser("init", help="make a new world in a folder here")
    init.add_argument("name", help='what to call it, such as "Lyrica Online"')
    init.set_defaults(run=_init)
    copy = commands.add_parser("clone", help="copy a world, to change as you like")
    copy.add_argument("world", help=WHICH)
    copy.add_argument("name", nargs="?", default="", help="what to call the copy")
    copy.set_defaults(run=_clone)
    worlds = commands.add_parser("worlds", help="list your worlds and the examples")
    worlds.set_defaults(run=_worlds)
    newer = commands.add_parser("update", help="install the newest Inkwold")
    newer.add_argument(
        "--from",
        dest="place",
        default="",
        metavar="ADDRESS[@BRANCH]",
        help="follow the releases of this repository, or one of its branches, from now on",
    )
    newer.set_defaults(run=lambda args: update(args.place))
    return parser


def main() -> None:
    args = build_parser().parse_args()
    logging.captureWarnings(True)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    try:
        raise SystemExit(args.run(args))
    except (WorldError, UpdateError) as error:
        print(error)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
