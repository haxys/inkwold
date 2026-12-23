"""Building blocks for content models: references, prose and the content-type registry."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, get_args, get_origin

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    WithJsonSchema,
    field_validator,
)

from engine.content.problems import Fault
from engine.content.rules import Condition, Conditions, Effect, Rule, RuleContext, passes

if TYPE_CHECKING:
    from engine.content.contentset import ContentSet


@dataclass(frozen=True, slots=True)
class Ref:
    """Marks a string field as the id of another definition of the given type."""

    type: str

    def __get_pydantic_json_schema__(self, core: Any, handler: Any) -> dict[str, Any]:
        schema: dict[str, Any] = handler(core)
        return {**schema, "x-ref": self.type}


AreaRef = Annotated[str, Ref("area")]
"""The id of an area. Content that names one that does not exist is reported."""
RoomRef = Annotated[str, Ref("room")]
"""The id of a room. Content that names one that does not exist is reported."""
ItemRef = Annotated[str, Ref("item")]
"""The id of an item. Content that names one that does not exist is reported."""
NpcRef = Annotated[str, Ref("npc")]
"""The id of an NPC. Content that names one that does not exist is reported."""
DialogueRef = Annotated[str, Ref("dialogue")]
"""The id of a dialogue. Content that names one that does not exist is reported."""
QuestRef = Annotated[str, Ref("quest")]
"""The id of a quest. Content that names one that does not exist is reported."""
HelpRef = Annotated[str, Ref("help")]
"""The id of a help topic. Content that names one that does not exist is reported."""
EventRef = Annotated[str, Ref("event")]
"""Something that can happen, which the game registers in Python and not in a file."""


class Definition(BaseModel):
    """One authored thing. Subclasses describe a content type's fields."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, populate_by_name=True, use_attribute_docstrings=True
    )
    id: str = Field(default="", exclude=True, json_schema_extra={"x-hidden": True})
    """Its area and key, such as ``quay.steps``. It comes from the file, not the fields."""

    @property
    def area(self) -> str:
        """The area it belongs to: the first part of its id."""
        return self.id.partition(".")[0]

    def faults(self) -> Iterator[Fault]:
        """Problems a field-by-field schema cannot see, as ``(path, message)``."""
        yield from ()

    def misfits(self, content: ContentSet) -> Iterator[Fault]:
        """Problems only visible with all content loaded, as ``(path, message)``."""
        yield from ()


class Part(BaseModel):
    """A nested piece of a definition."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, populate_by_name=True, use_attribute_docstrings=True
    )


BLANKS = ("name", "here", "this")
"""What authored text can leave blank: the reader, the room, and the thing it is about."""


class Passage(Part):
    """A paragraph shown only when its conditions hold for the reader."""

    when: Conditions = ()
    text: str
    """What is shown."""

    @field_validator("text")
    @classmethod
    def _known_blanks(cls, value: str) -> str:
        unknown = sorted(set(re.findall(r"\{(\w*)\}", value)) - set(BLANKS))
        if unknown:
            known = ", ".join("{" + b + "}" for b in BLANKS)
            raise ValueError(f"nothing fills in {{{unknown[0]}}} here; there is {known}")
        return value


def _passages(value: Any) -> Any:
    if isinstance(value, (str, dict)):
        value = [value]
    if isinstance(value, (list, tuple)):
        return [{"text": v} if isinstance(v, str) else v for v in value]
    return value


Prose = Annotated[
    tuple[Passage, ...],
    BeforeValidator(_passages),
    WithJsonSchema({"type": "string", "x-prose": True}),
]
"""Text, or a list mixing text with ``{when, text}`` passages. Passing ones are joined."""


def read(prose: tuple[Passage, ...], ctx: RuleContext) -> str:
    """The passages a reader would see, as one piece of text."""
    return " ".join(p.text.strip() for p in prose if passes(p.when, ctx))


@dataclass(frozen=True, slots=True)
class ContentType:
    """A kind of definition: its schema, its file name in an area folder, and its help."""

    name: str
    model: type[Definition]
    file: str
    help: str
    example: str
    """A minimal valid definition, as YAML. Used by the reference docs, forms and tests."""
    shared: bool = False
    """Whether rules in any area may use it freely, as with items. An effect that names
    anything else needs permission to build where that is."""


def references(definition: BaseModel) -> Iterator[tuple[tuple[str | int, ...], str, str]]:
    """Every reference in a definition as ``(path, type, id)``, including inside rules."""
    for name, info in type(definition).model_fields.items():
        value = getattr(definition, name)
        if value is None or value == ():
            continue
        marks = [m for m in info.metadata if isinstance(m, Ref)]
        key = info.alias or name
        if marks and isinstance(value, str):
            yield (key,), marks[0].type, value
        else:
            yield from _within((key,), info.annotation, value)


def rules_in(value: Any, path: tuple[str | int, ...] = ()) -> Iterator[tuple[Any, Rule]]:
    """Every condition and effect inside a definition, with the path to it."""
    if isinstance(value, Rule):
        yield path, value
        path = (*path, value.rule_name)
    if isinstance(value, BaseModel):
        for name, info in type(value).model_fields.items():
            yield from rules_in(getattr(value, name), (*path, info.alias or name))
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from rules_in(item, (*path, key))
    elif isinstance(value, (tuple, list)):
        for index, item in enumerate(value):
            yield from rules_in(item, (*path, index))


def _within(
    path: tuple[str | int, ...], annotation: Any, value: Any
) -> Iterator[tuple[tuple[str | int, ...], str, str]]:
    if isinstance(value, Rule):
        for inner, kind, target in references(value):
            yield (*path, value.rule_name, *inner), kind, target
    elif isinstance(value, BaseModel):
        for inner, kind, target in references(value):
            yield (*path, *inner), kind, target
    elif isinstance(value, str):
        mark = _mark(annotation)
        if mark and value:
            yield path, mark.type, value
    elif isinstance(value, dict):
        for key, item in value.items():
            key_mark = _mark(_argument(annotation, 0))
            if key_mark:
                yield (*path, key), key_mark.type, key
            yield from _within((*path, key), _argument(annotation, -1), item)
    elif isinstance(value, (tuple, list)):
        for index, item in enumerate(value):
            yield from _within((*path, index), _argument(annotation, 0), item)


def _strip(annotation: Any) -> Any:
    """Unwrap ``Optional`` so its inner annotation can be inspected."""
    if get_origin(annotation) is Annotated:
        return annotation
    options = [a for a in get_args(annotation) if a is not type(None)]
    if len(options) == 1 and type(None) in get_args(annotation):
        return options[0]
    return annotation


def _mark(annotation: Any) -> Ref | None:
    annotation = _strip(annotation)
    if get_origin(annotation) is Annotated:
        return next((m for m in get_args(annotation)[1:] if isinstance(m, Ref)), None)
    return None


def _argument(annotation: Any, position: int) -> Any:
    annotation = _strip(annotation)
    if get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    args = [a for a in get_args(annotation) if a is not Ellipsis]
    return args[position] if args else None


__all__ = [
    "AreaRef",
    "Condition",
    "Conditions",
    "ContentType",
    "Definition",
    "DialogueRef",
    "Effect",
    "EventRef",
    "HelpRef",
    "ItemRef",
    "NpcRef",
    "Part",
    "Passage",
    "Prose",
    "QuestRef",
    "Ref",
    "RoomRef",
    "read",
    "references",
    "rules_in",
]
