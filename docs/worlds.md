# Worlds of your own

You can start from nothing much, or from one of the examples. Either way you get a folder that is yours: it can go
anywhere, and into version control, and no update of Inkwold touches it.

## Start small

```sh
inkwold init "Lyrica Online"
inkwold serve lyrica_online
```

The first makes a folder called `lyrica_online` where you are. It holds two rooms, somebody to talk to, a thing
to find, a short quest, and one rule written in Python so that you can see how that is done. Its `README.md` says what
each file is for. Open <http://127.0.0.1:8000> and look round, then change a file in `content/` and save it. The open
world changes with it.

The [builder guide](builder-guide.md) teaches the content, and [Make a new game](make-a-game.md) the Python.

## Start from an example

```sh
inkwold worlds
inkwold clone cairnhold "My Valley"
inkwold serve my_valley
```

You get all of it, code as well as content. Leave the new name out to keep the old one. You can clone your own
worlds too. Saves and accounts are never copied.

The examples themselves can't be changed where they are installed, so that an update can replace them. Trying to
build in one tells you to clone it.

## Which world a name means

`inkwold serve my_valley` looks for:

1. a world called that in the folder you are in, or the folder itself
2. one that you made or opened before, wherever it was
3. an example

It prints which one it opened. Capitals, spaces and dashes make no difference, so `"My Valley"` works as well. A path
always works: `inkwold serve ../worlds/my_valley`. Inside a world's folder you can leave the name out. The other
commands find worlds in the same way.

If you move a world, open it once by its path, and its name works again.

## Where its saves are

A world is saved in its own `var` folder. Examples are saved in yours:

| On | In |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Inkwold\saves` |
| Mac | `~/Library/Application Support/Inkwold/saves` |
| Linux | `~/.local/share/inkwold/saves` |

Set `INKWOLD_HOME` to keep them elsewhere.

## Check it

```sh
inkwold check lyrica_online
```

finds mistakes in the content, and where content and Python disagree. If there is a `playthrough.txt`, it is played as
well: lines with `>` are typed by a new player, and the lines under each must be in the answer. Keep one, and you will
know when a change breaks the way through.

`inkwold.toml` notes the version a world was made with. A new major version may change what worlds rely on, so the first
start after one says so, and `check` says what no longer fits.

## Other people's worlds

A world can contain Python, and Python can do anything that you can. Open worlds only from people you trust.
