# $title

A shared text world, made with Inkwold $version.

```sh
inkwold serve $name
```

Then open <http://127.0.0.1:8000>. Inside this folder, `inkwold serve` is enough.

## What is here

| | |
| --- | --- |
| `content/` | The places, people, things, conversations and quests, in YAML. Save a file while the world is open and it changes at once |
| `__init__.py` | The world's name, where players begin, and which rules it has |
| Other `.py` files | Rules of its own. You may not need any |
| `web/theme.css` | Its colours and letters |
| `playthrough.txt` | If it is here, `inkwold check` types what it says and makes sure of the answers |
| `inkwold.toml` | Marks this folder as a world. Keep it |
| `var/` | Saves and the log, once you have played. Delete it to start the world again |

## Build from inside it

Join once so that your name exists, stop the server with Ctrl+C, and make yourself its builder:

```sh
inkwold grant $name YourName "builder:*"
```

Start it again and type `build`. What you publish is written to `content/`.

## Check it

```sh
inkwold check $name
```

says what is wrong, and in which line. Keep this folder in version control, and leave `var/` out.
A world is a program, so only open ones from people you trust.
