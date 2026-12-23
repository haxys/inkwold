"""Commands for drafting a change to the world."""

from __future__ import annotations

import re
from typing import Any

from engine.content.definitions import COMPASS, OPPOSITE
from engine.content.yaml import dump_yaml, parse_yaml
from engine.server.building.asking import building, drafted, id_of, named, show_code, type_of
from engine.server.turns import SessionTurn
from engine.server.wizard import Wizard
from engine.studio.author import Author, Rejected
from engine.studio.forms import as_data, catalogue, form_for
from engine.studio.studio import Studio
from engine.text import closest


def _name(turn: SessionTurn, type: str) -> str:
    """The name typed. Items are named without an article, which the game adds itself."""
    name = turn.text("name")
    return re.sub(r"^(an?|the)\s+", "", name, flags=re.I) if type == "item" else name


def _filled(value: Any) -> Any:
    """An example without the blanks in it, however deep they are."""
    if isinstance(value, dict):
        return {k: _filled(v) for k, v in value.items() if k is not None and v is not None}
    if isinstance(value, list):
        return [_filled(v) for v in value if v is not None]
    return value


@building(
    "build create",
    "{type:word} {id:word}",
    "{type:word} {id:word} {name:words}",
    help="Draft something new.",
    verbs=["build new"],
    details="Ids are an area and a short name, such as quay.lamp_shop. A new room starts "
    "unconnected; use “build link” to join it to the world.",
    examples=["build create item {area}.brass_key brass key"],
)
def create(turn: SessionTurn) -> None:
    type, id = named(turn)
    room = turn.room or turn.world.game.settings.start_room
    example = turn.host.content.types.by_name[type].example.replace("{room}", room)
    # What else the example leaves open, only the builder knows. Validation will ask for it.
    # Doubled braces are the ones that stay, as in “{{what}}”.
    blanked = re.sub(r"\{\{(\w+)\}\}|\{\w+\}", lambda m: f"{{{m[1]}}}" if m[1] else "null", example)
    raw = _filled(parse_yaml(blanked))
    titled = next((k for k in ("name", "title") if k in raw), None)
    if titled:
        default = id.partition(".")[2].replace("_", " ") or id
        raw[titled] = _name(turn, type) or (default if type == "item" else default.title())
    turn.studio.create(turn.author, type, id, raw)
    drafted(turn, type, id)


@building(
    "build set",
    "{type:word} {id:word} {path:word} {value:words}",
    help="Change one field of something.",
    details="The field can be a path: exits.north, stages.begin.journal, or nouns+ to add to a "
    "list. Plain text needs no quotes. Lists and rules are written as YAML: [a, b] or "
    "{when: {flag: rang}}. “here” stands for the room you are in.",
    examples=[
        "build set room here description Rain drums on the awning.",
        "build set item {area}.brass_key nouns [key]",
    ],
)
def set_(turn: SessionTurn) -> None:
    type = type_of(turn)
    id, path = id_of(turn, type), turn.text("path")
    studio = turn.studio
    value = studio.parse_value(type, path, turn.text("value"))
    studio.set(turn.author, type, id, path, value)
    drafted(turn, type, id)


@building(
    "build unset",
    "{type:word} {id:word} {path:word}",
    help="Remove one field of something.",
)
def unset(turn: SessionTurn) -> None:
    type, id = named(turn)
    turn.studio.set(turn.author, type, id, turn.text("path"), None)
    drafted(turn, type, id)


def form_message(
    studio: Studio, author: Author, type: str, id: str, raw: dict[str, Any]
) -> dict[str, Any]:
    """Everything a client needs to draw an editor for one definition."""
    content = studio.live()
    return {
        "t": "form",
        "type": type,
        "id": id,
        "raw": raw,
        "yaml": dump_yaml(raw),
        "base": studio.base(author, type, id),
        "fields": as_data(form_for(content.types.by_name[type].model)),
        "rules": catalogue(content.book),
        "refs": {kind: content.ids(kind) for kind in (*content.types.by_name, "event")},
    }


@building(
    "build edit",
    "{type:word} {id:word}",
    help="Open a guided form for something.",
    verbs=["build form"],
    details="In the browser this opens an editor beside the world. In a terminal you are asked "
    "for each field in turn.",
)
def edit(turn: SessionTurn) -> None:
    type, id = named(turn)
    host, session = turn.host, turn.session
    raw = host.studio.raw(session.author, type, id)
    if raw is None:
        raise Rejected(f"There is no {type} called {id!r}. Try “build create {type} {id}” first.")
    if getattr(session.client, "forms", False):
        session.client.send(form_message(host.studio, session.author, type, id, raw))
        return
    session.wizard = Wizard(session, type, id, raw)
    session.wizard.begin()


@building(
    "build show",
    "{type:word} {id:word}",
    help="Show how something is written.",
)
def show(turn: SessionTurn) -> None:
    type, id = named(turn)
    raw = turn.studio.raw(turn.author, type, id)
    if raw is None:
        raise Rejected(f"There is no {type} called {id!r}.")
    show_code(turn, dump_yaml({id.partition(".")[2] or id: raw}))


@building(
    "build link",
    "{way:word} to {target:word}",
    "{way:word} to {target:word} one-way|oneway",
    help="Join the room you are in to another.",
    details="Compass directions get a matching way back unless you add “one-way”.",
    examples=["build link north to {room}"],
)
def link_rooms(turn: SessionTurn) -> None:
    here, way, target = turn.room, turn.text("way").lower(), turn.text("target")
    if not here:
        raise Rejected("You need to be standing in a room.")
    if way not in COMPASS and (near := closest(way, COMPASS, 0.7)):
        raise Rejected(f"Did you mean {near}? Nothing was changed.")
    one_way = turn.raw.lower().endswith(("one-way", "oneway"))
    back = "" if one_way or way not in COMPASS else OPPOSITE[way]
    changed = turn.studio.link(turn.author, here, way, target, back)
    if not changed:
        turn.tell(f"{here} and {target} are joined that way already. Nothing was changed.")
        return
    both = f", and {back} from there comes back" if back else ""
    turn.tell(f"Now {way} from {here} leads to {target}{both}.", "notice")
    for id in changed:
        drafted(turn, "room", id)
    if not back:
        turn.tell(f"There is no way back from {target} yet. Go there to add one.", "quiet")


@building(
    "build clone",
    "{type:word} {source:word} as|to {id:word}",
    help="Start something new from a copy.",
    verbs=["build copy"],
)
def clone(turn: SessionTurn) -> None:
    type = type_of(turn)
    source = id_of(turn, type, "source")
    turn.studio.clone(turn.author, type, source, turn.text("id"))
    drafted(turn, type, turn.text("id"))


@building(
    "build delete",
    "{type:word} {id:word}",
    help="Draft the removal of something.",
    verbs=["build remove"],
)
def delete(turn: SessionTurn) -> None:
    type, id = named(turn)
    users = turn.studio.delete(turn.author, type, id)
    turn.tell(f"Drafted the removal of {type} {id}.", "notice")
    if users:
        turn.tell(f"Still used by {', '.join(users[:10])}. Change those too.", "warning")


@building(
    "build discard",
    "all",
    "{type:word} {id:word}",
    help="Throw away a draft, or all of them.",
)
def discard(turn: SessionTurn) -> None:
    author = turn.author
    count = turn.studio.discard(author, *(named(turn) if turn.has("type") else ()))
    turn.tell(f"Discarded {count} draft{'' if count == 1 else 's'}.")


@building(
    "build keep",
    "{type:word} {id:word}",
    help="After a conflict, keep your version.",
    details="Your draft will replace the newer version when you publish. Look at “build diff” "
    "first.",
)
def keep(turn: SessionTurn) -> None:
    type = type_of(turn)
    turn.studio.rebase(turn.author, type, id_of(turn, type))
    turn.tell("Your version will be used. “build diff” shows what that replaces.", "notice")
