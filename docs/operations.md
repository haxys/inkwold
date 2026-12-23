# Operations

From a copy of the source, put `uv run` before every command here. `long_ebb` stands for any world.

## Starting

```sh
inkwold serve long_ebb --host 127.0.0.1 --port 8000 --telnet 4000
inkwold worlds
```

| Option | Does |
| --- | --- |
| `--host` | Address to listen on. Only this machine unless you change it |
| `--port`, `--telnet` | Web and terminal ports. `--telnet 0` turns the terminal off |
| `--data` | Where saved state goes. It comes before the command: `inkwold --data /srv/inkwold serve …`. By default a world's own `var` folder, and for examples [one of yours](worlds.md#where-its-saves-are) |
| `--seed` | The random seed a new world starts from |
| `--speed` | How fast the clock runs. 2 is twice as fast |
| `--max-players` | Connections allowed at once |
| `--record` | Write every input to a file for `inkwold replay` |
| `--log` | Where the log goes. `-` is the terminal |

## Letting other people in

It listens on this machine only. To open it up, put it behind a web server that does HTTPS, such as Caddy
or nginx, and leave `--host` as it is. The proxy must pass WebSocket upgrades for `/play` and keep the
`Host` header, because connections from pages on other sites are refused. It must also set
`X-Forwarded-For`, which Caddy does by itself. Sign-in limits and the guard on `/metrics` go by that address.

Terminal connections are not encrypted, passwords included. Leave that port closed to the outside.

## Roles

Joining needs only a name. Whoever joins holds a token in their browser, and can set a password to come
back from elsewhere. Make the first administrator from the command line, with the server stopped:

```sh
inkwold grant long_ebb Ada admin
```

After that use `admin grant` in the game. Roles are `admin`, `builder:*` and `builder:<area>`. What
administrators do is kept, and `admin audit` shows it. A builder of one area can't publish rules that
act on other areas or on everyone, but can give things to players who come by.

A role, a mute or a ban is for the person, whichever of their characters you name.

`admin mute`, `admin kick` and `admin ban` deal with people. `admin announce` tells everyone something.

## Watching it

`admin` in the browser opens a live view: who is on, timings, content problems and recent warnings. Outside:

```sh
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/metrics
```

`/health` answers 503 if the clock has stopped or the world has not been saved lately. That is
the one to restart on.

`/metrics` is in the Prometheus text format and answers only to this machine. The log is one JSON object a line, in
`<world>.log` where it is saved, kept to 10 MB with five older files. It never holds passwords, tokens or what
people say.

If the clock is late, the world runs slow but nothing is lost. If command times grow, look at `/metrics` first and
compare with the measurements for [The Long Ebb](performance.md) and [Cairnhold](performance-cairnhold.md).

## Backing up

Two things matter: the database `<world>.db`, and the content folder if anyone builds in the game. SQLite can be
copied while it is running:

```sh
sqlite3 long_ebb/var/long_ebb.db ".backup long_ebb-backup.db"
```

Or stop the server and copy the file. To restore, stop, put it back, and start. Keep the content folder in version control.

## When it stops badly

Start it again. The world is saved every 30 seconds, and what was typed since is in a journal
that is replayed on starting. If the program dies, at most the last twentieth of a second is lost. If the whole
machine loses power it can be a little more.

A fault in the game's rules can't stop it from starting. Whatever fails while the journal is replayed is
logged and skipped, as it was the first time.

You can edit content while the server is down. What was typed before is replayed on the content it was
typed against, and your edits come in after it, as if you had published them. If you left a file broken, its last
good version is used and the log says so.

A recording made with `--record` is written as it goes. After a crash it ends early, and `inkwold replay` says
that there is no end state to compare. It is still the best thing to attach to a bug report.

## Changing content while it runs

Edit the files. They are picked up in about a second and checked first. `inkwold check long_ebb` checks them
without a server. A mistake keeps the last good version live and shows in `admin problems`.

## Upgrading

Stop, back up, update, start. New fields on saved state take their defaults. Saved parts the code no
longer knows are dropped with a warning in the log. The end of a recording made by older code may differ.

## Updating

Stop every world, then run `inkwold update`. On Windows it goes on in a window of its own, because a program there can't replace itself
while it runs. Running the [installer's line](../README.md#install-it) again does the same. Take a backup first if anyone plays there. Worlds and
saves stay as they are. After a new major version, run `inkwold check` before you open a world to others.

To try what is coming, follow a branch. Every update after that goes to its newest commit, until you go back to the releases:

```sh
inkwold update --from https://github.com/haxys/inkwold@dev
inkwold update --from https://github.com/haxys/inkwold
```

A branch may hold work that isn't finished, and saves it has written may not open in an older version. Back up before you change
over. The address can be of any repository on GitHub that Inkwold can be installed from, and whatever is there runs as you, so name only those
you trust.

## Publishing a release

This is for whoever keeps the repository. Set `version` in `pyproject.toml`, then push a tag that matches it, such as `v0.9.1`. The
release workflow runs the installers on Windows, Mac and Linux, and publishes the package with them if they all work.
`uv run python -m tools.release owner/repo` makes the same files in `dist/` without publishing anything.
