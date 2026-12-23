"""Forms generated from content schemas.

A form is a tree of :class:`Field` that both the browser editor and the terminal wizard
walk. Nothing here names a content type, so one a game adds gets an editor for free.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from pydantic import BaseModel

from engine.content.rules import Rule, RuleBook

Widget = Literal[
    "text",
    "long",
    "number",
    "flag",
    "choice",
    "ref",
    "list",
    "map",
    "group",
    "rules",
    "prose",
    "any",
]


@dataclass(frozen=True, slots=True)
class Field:
    """One thing to fill in. ``item`` describes list and map members, ``fields`` a group's."""

    name: str
    widget: Widget
    help: str = ""
    required: bool = False
    default: Any = None
    ref: str = ""
    choices: tuple[Any, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    whole: bool = False
    """Whether a number can't have a fraction."""
    fields: tuple[Field, ...] = ()
    item: Field | None = None
    key_ref: str = ""


LONG_TEXT = {"description", "body", "journal", "text", "say", "summary", "hint"}

USUALLY = {
    "when": "These must all hold. Leave it out for always.",
    "do": "What happens then.",
    "tags": "Words that rules and commands can look for.",
    "count": "How many.",
    "item": "Which kind of thing.",
    "npc": "Who. Left out, it is whoever this belongs to, where that makes sense.",
    "room": "Which place. Left out, it is here, where that makes sense.",
    "quest": "Which quest.",
    "of": "The conditions it applies to.",
    "text": "The words. {name} is the player, {here} the place, {this} the thing itself.",
    "tone": "How it is set on the page.",
    "pronouns": "How they are spoken of.",
    "tag": "The tag to look for.",
}
"""What a field means where its own schema doesn't say, for names that recur."""


def form_for(model: type[BaseModel]) -> tuple[Field, ...]:
    """The fields of a model, in the order they are declared."""
    schema = model.model_json_schema(by_alias=True)
    return _group(schema, schema.get("$defs", {}), ())


def _group(
    schema: dict[str, Any], defs: dict[str, Any], trail: tuple[str, ...]
) -> tuple[Field, ...]:
    required = set(schema.get("required", ()))
    return tuple(
        _field(name, part, defs, name in required, trail)
        for name, part in schema.get("properties", {}).items()
        if not part.get("x-hidden")
    )


def _field(
    name: str, part: dict[str, Any], defs: dict[str, Any], required: bool, trail: tuple[str, ...]
) -> Field:
    """One field, from its part of a schema. ``trail`` names the models it is inside."""
    default = part.get("default")
    base: dict[str, Any] = {
        "name": name,
        "help": part.get("description") or USUALLY.get(name, ""),
        "required": required,
        "default": None if default in (None, [], {}, "") else default,
    }
    found = _unwrapped(part)
    if "$ref" in found:
        target = found["$ref"].rpartition("/")[2]
        if target in trail:
            return Field(widget="any", **base)
        inner = defs[target]
        base["help"] = base["help"] or inner.get("description", "")
        return Field(widget="group", fields=_group(inner, defs, (*trail, target)), **base)
    if marked := _marked(found):
        return Field(**base, **marked)
    kind = found.get("type")
    if kind == "array" and not ("prefixItems" in found and "items" not in found):
        item = _field("", found.get("items") or {}, defs, True, trail)
        return Field(widget="list", item=item, **base)
    if kind == "object" and "properties" not in found:
        values = found.get("additionalProperties")
        item = _field("", values if isinstance(values, dict) else {}, defs, True, trail)
        key_ref = found.get("propertyNames", {}).get("x-ref", "")
        return Field(widget="map", item=item, key_ref=key_ref, **base)
    if kind in ("integer", "number"):
        return Field(widget="number", **base, **_limits(found, kind == "integer"))
    if kind == "boolean":
        return Field(widget="flag", **base)
    if kind == "string":
        return Field(widget="long" if name in LONG_TEXT else "text", **base)
    return Field(widget="any", **base)


def _unwrapped(part: dict[str, Any]) -> dict[str, Any]:
    """A schema without the wrapping that says a field may be left out."""
    for wrapping in ("anyOf", "allOf"):
        if wrapping in part:
            options = [option for option in part[wrapping] if option.get("type") != "null"]
            if len(options) == 1:
                part = {**options[0], **{k: v for k, v in part.items() if k != wrapping}}
            elif wrapping == "anyOf":
                return {}
    return part


def _marked(part: dict[str, Any]) -> dict[str, Any]:
    """What the engine's own marks in a schema, or a list of choices, make of a field."""
    if "x-rules" in part:
        return {"widget": "rules", "ref": part["x-rules"]}
    if "x-prose" in part:
        return {"widget": "prose"}
    if "x-ref" in part:
        return {"widget": "ref", "ref": part["x-ref"]}
    if "enum" in part:
        return {"widget": "choice", "choices": tuple(part["enum"])}
    return {}


def _limits(part: dict[str, Any], whole: bool) -> dict[str, Any]:
    """The least and most a number may be. Whole numbers above 0 are those from 1."""
    above, below = part.get("exclusiveMinimum"), part.get("exclusiveMaximum")
    if whole:
        above = above + 1 if above is not None else None
        below = below - 1 if below is not None else None
    return {
        "whole": whole,
        "minimum": part.get("minimum", above),
        "maximum": part.get("maximum", below),
    }


def as_data(fields: tuple[Field, ...]) -> list[dict[str, Any]]:
    """Fields as JSON, leaving out what does not apply."""

    def trim(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: trim(v) for k, v in value.items() if v not in (None, (), "", False)}
        return [trim(v) for v in value] if isinstance(value, (list, tuple)) else value

    return [trim(asdict(field)) for field in fields]


def catalogue(book: RuleBook) -> dict[str, list[dict[str, Any]]]:
    """Every condition and effect with its fields, for editors and the reference docs."""

    def entries(table: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for name, rule in sorted(table.items()):
            cls: type[Rule] = rule
            doc = " ".join((cls.__doc__ or "").split())
            out.append({"name": name, "help": doc, "fields": as_data(form_for(cls))})
        return out

    return {"condition": entries(book.conditions), "effect": entries(book.effects)}


def field_at(fields: tuple[Field, ...], path: list[str]) -> Field | None:
    """The field a dotted path leads to, stepping through lists and maps."""
    current: Field | None = None
    level = fields
    for step in path:
        if current is not None and current.widget in ("list", "map"):
            current = current.item
        else:
            current = next((f for f in level if f.name == step), None)
        if current is None:
            return None
        level = current.fields
    return current
