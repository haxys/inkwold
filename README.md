# Inkwold

A server and engine for shared text worlds, with three games on it:

- **The Long Ebb.** Forty years ago the sea left a harbour, and people built a town on the bare
  seabed. It is coming back. The walls remember what happened, the townsfolk repeat something
  slightly different, and the law is whatever was last voted for.
- **Dead Air.** One night, about twelve minutes long, alone at a small-town radio station. Keep
  something on the air until six. Silence lets something else in.
- **Cairnhold.** A walled town in a mountain pass, and a wolf at the gate. A fantasy role-playing game:
  fight, burn or sneak, or never draw a blade and live by what you dig up, make and sell. The work never runs out.

You play in a browser, or in a plain terminal. Everything in all of them can be changed from inside
the running game.

## Install it

On Windows, in PowerShell or a command prompt:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://github.com/haxys/inkwold/releases/latest/download/install.ps1 | iex"
```

On a Mac or Linux:

```sh
curl -LsSf https://github.com/haxys/inkwold/releases/latest/download/install.sh | sh
```

It needs no administrator, and fetches Python by itself with [uv](https://docs.astral.sh/uv/). Then, in a new terminal:

```sh
inkwold serve cairnhold
```

Open <http://127.0.0.1:8000>, type a name, and step in. Terminal players can `telnet 127.0.0.1 4000`. Press Ctrl+C to
stop. Everything is saved, and the next start carries on from there.

`inkwold update` installs the newest version. Stop your worlds first. (0.9.0 came before that command, so run the install line again
instead.) `uv tool uninstall inkwold` removes it. Neither touches worlds or saves.

## Make your own

```sh
inkwold init "Lyrica Online"
inkwold clone cairnhold "My Valley"
```

The first makes a small new world in a folder here, and the second a copy of an example. `inkwold serve lyrica_online`
opens yours. [Worlds of your own](docs/worlds.md) has the rest.

To build from inside a world, join it once so that your name exists, then stop the server and give yourself a role:

```sh
inkwold grant lyrica_online YourName "builder:*"
```

Start the server again and type `build`. The [builder guide](docs/builder-guide.md) walks through making a place, a
person, a thing and a quest.

## Run it from the source

You need uv, and a copy of this repository.

```sh
uv sync
uv run inkwold serve long_ebb
```

Here the examples can be edited in place, and are saved in `var/`. To run two at once, give each its own ports:

```sh
uv run inkwold serve dead_air --port 8001 --telnet 4001
```

## Check it

```sh
./accept
```

runs every check there is and says what it found. In PowerShell or cmd use `.\accept`. The 30-minute
load run is separate: `./accept --load`. While working, `uv run python -m tools.check` is quicker.

## Read about it

| For | Read |
| --- | --- |
| Players | [Player guide](docs/player-guide.md) |
| Builders | [Builder guide](docs/builder-guide.md), [content reference](docs/reference/content.md), [conditions and effects](docs/reference/rules.md) |
| Making your own world | [Worlds of your own](docs/worlds.md) |
| Adding rules in Python | [Make a new game](docs/make-a-game.md), [API reference](docs/reference/api.md) |
| Working on the engine | [Architecture](docs/architecture.md), [decisions](docs/decisions/README.md) |
| Running a server | [Operations](docs/operations.md) |
| Every command | [Command reference](docs/reference/commands.md) |

Inkwold is under the [MIT License](LICENSE), examples included. The games' fonts and the engine's are under the SIL Open Font License; each folder holds its copy.
