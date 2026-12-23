"""Turning authored data into a definition, or an explanation of what is wrong with it."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from engine.content.problems import Fault, Spot
from engine.content.rules import RuleBook
from engine.content.types import ContentType, Definition
from engine.text import near_miss


def validate(
    content_type: ContentType, id: str, raw: Any, book: RuleBook
) -> tuple[Definition | None, list[Fault]]:
    """Build a definition, or explain what is wrong with it as ``(path, message)`` pairs."""
    if not isinstance(raw, dict):
        return None, [((), f"expected fields for a {content_type.name}, found {raw!r}")]
    if "id" in raw:
        return None, [(("id",), "ids come from the file and key; remove this line")]
    try:
        definition = content_type.model.model_validate({**raw, "id": id}, context={"rules": book})
    except ValidationError as error:
        return None, [_explain(content_type, item) for item in error.errors()]
    return definition, list(definition.faults())


def _explain(content_type: ContentType, error: Any) -> Fault:
    """A Pydantic error, as it would be said to someone who has never heard of Pydantic."""
    spot = (*error["loc"], *(error.get("ctx") or {}).get("path", ()))
    found = error.get("input")
    match error["type"]:
        case "extra_forbidden":
            message = f"unknown field {spot[-1]!r}{_fields(content_type, spot)}"
        case "missing":
            message = f"required field {spot[-1]!r} is missing; add it"
        case "string_type":
            message = f"expected text, found {found!r}; put it in quotes"
        case "tuple_type" | "list_type":
            message = f"expected a list, such as [{found}]"
        case "dict_type":
            message = f"expected names and values, such as {{name: value}}, found {found!r}"
        case _:
            message = str(error["msg"]).removeprefix("Value error, ")
    return spot, message


def _fields(content_type: ContentType, spot: Spot) -> str:
    """What a misspelt field might have been, or else every field there is."""
    fields = content_type.model.model_fields.items()
    known = [info.alias or name for name, info in fields if name != "id"]
    if near := near_miss(str(spot[-1]), known):
        return near
    return f"; a {content_type.name} has: {', '.join(known)}" if len(spot) == 1 else ""
