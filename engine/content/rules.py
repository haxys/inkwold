"""Conditions and effects: the vocabulary builders compose behaviour from.

Python registers named rules in a :class:`RuleBook`; content files refer to them by name.
A rule in YAML is a one-key mapping, ``{give_item: quay.lantern}``. A bare value fills the
rule's first field, so ``give_item: quay.lantern`` and ``give_item: {item: quay.lantern}``
mean the same thing.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, cast

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    PrivateAttr,
    ValidationError,
    ValidationInfo,
    WithJsonSchema,
)
from pydantic_core import PydanticCustomError

from engine.text import near_miss

if TYPE_CHECKING:
    from engine.content.contentset import ContentSet
    from engine.world.entity import Entity
    from engine.world.events import Event
    from engine.world.world import World


@dataclass(slots=True)
class RuleContext:
    """What a rule can see: who acted, where, what owns the rule, and why it fired."""

    world: World
    actor: Entity | None = None
    """Who did it, or who is reading."""
    here: Entity | None = None
    """The room it happens in."""
    this: Entity | None = None
    """The thing whose definition holds the rule."""
    event: Event | None = None
    """What set off the trigger, if a trigger it is."""


class Rule(BaseModel):
    """Base for conditions and effects. The docstring becomes the generated reference."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, populate_by_name=True, use_attribute_docstrings=True
    )
    rule_name: ClassVar[str] = ""
    _raw: Any = PrivateAttr(default=None)

    @property
    def raw(self) -> Any:
        """The rule as authored, so it can be stored and run later."""
        return self._raw

    def faults(self, content: ContentSet) -> Iterator[str]:
        """Problems only visible with all content loaded, such as a misspelt quest stage."""
        yield from ()


class Condition(Rule):
    """Something content can ask. Fields are its parameters; the docstring is its reference."""

    def test(self, ctx: RuleContext) -> bool:
        """Whether it holds. It must change nothing."""
        raise NotImplementedError


class Effect(Rule):
    """Something content can do. Fields are its parameters; the docstring is its reference."""

    def apply(self, ctx: RuleContext) -> None:
        """Do it. ``ctx.actor`` may be None, as when time passing set this off."""
        raise NotImplementedError

    def repeat(self, ctx: RuleContext, times: int) -> None:
        """Do it several times over. One that adds up may do it all at once, and say so once."""
        for _ in range(times):
            self.apply(ctx)

    def worldwide(self) -> bool:
        """Whether it is felt beyond its own area, as a world-wide flag is.

        Only those who may build everywhere can publish an effect that says so.
        """
        return False


@dataclass(frozen=True, slots=True)
class Goal:
    """A kind of thing that repeated work can ask for."""

    name: str
    says: str
    """What there is to do, with a blank for what it is about: 'Go to {what}.'"""
    needs: tuple[str, ...]
    """The fields of a task that it uses. The first is what it is about."""
    event: type[Event] | None = None
    counts: Callable[[World, Any], Iterable[tuple[str, str, int]]] | None = None
    """``(world, event) -> (player id, content id, how many)`` for everyone it counts for."""


@dataclass(frozen=True, slots=True)
class GroupKind:
    """A sort of group that players can form, such as a crew for an evening or a lasting club."""

    name: str
    """What it is called, and the word its commands begin with."""
    most: int = 6
    """How many it may have."""
    lasting: bool = False
    """Whether it has a name and officers, and outlives the evening. Those that don't last end by
    themselves, and share quests while they do."""
    short: str = ""
    """A shorter word for speaking to it, such as *p*."""
    gauge: str = ""
    """The gauge to show beside each member, so that they can look out for each other."""
    bank: int = 0
    """How many things its members can keep together, besides money. Only for one that lasts, and it
    needs mail, which is how the last of them gets it all back."""
    bank_at: str = ""
    """The tag of rooms where its bank is used. Without it, that can be done anywhere."""
    projects: bool = False
    """Whether its members can work towards something together, made as ``project``. Only for one
    that has a bank, which is where they hand things in."""


class RuleBook:
    """The conditions and effects one game offers its builders."""

    def __init__(self) -> None:
        self.conditions: dict[str, type[Condition]] = {}
        self.effects: dict[str, type[Effect]] = {}
        self.events: dict[str, type[Event]] = {}
        """What triggers can react to."""
        self.goals: dict[str, Goal] = {}
        """What repeated work can ask for, in games that have any."""
        self.places: dict[str, bool] = {}
        """Where characters can wear things, if they can, and whether it is in their hands."""
        self.groups: dict[str, GroupKind] = {}
        """The kinds of group players can form, in games that have any."""

    def add_condition(self, name: str, condition: type[Condition]) -> None:
        _claim(self.conditions, name, condition)

    def add_effect(self, name: str, effect: type[Effect]) -> None:
        _claim(self.effects, name, effect)

    def add_goal(self, goal: Goal) -> None:
        if goal.name in self.goals:
            raise ValueError(f"goal {goal.name!r} is already registered")
        self.goals[goal.name] = goal

    def parse_conditions(self, value: Any) -> tuple[Condition, ...]:
        parsed = _parse(value, self.conditions, "condition", {"rules": self})
        return cast(tuple[Condition, ...], parsed)

    def parse_effects(self, value: Any) -> tuple[Effect, ...]:
        return cast(tuple[Effect, ...], _parse(value, self.effects, "effect", {"rules": self}))


def _claim(table: dict[str, Any], name: str, cls: type[Rule]) -> None:
    if name in table:
        raise ValueError(f"rule {name!r} is already registered by {table[name].__qualname__}")
    if not (cls.__doc__ or "").strip():
        raise ValueError(f"rule {name!r} needs a docstring: it is the builder's reference")
    cls.rule_name = name
    table[name] = cls


def _problem(message: str, *path: str | int) -> PydanticCustomError:
    safe = message.replace("{", "{{").replace("}", "}}")
    return PydanticCustomError("rule", safe, {"path": list(path)})


def _parse[R: Rule](
    value: Any, table: dict[str, type[R]], noun: str, context: dict[str, Any]
) -> tuple[Rule, ...]:
    """Rules from a list of them, or from just the one."""
    if value is None:
        return ()
    if isinstance(value, (dict, str)):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise _problem(f"expected a list of {noun}s, each like 'name: value'")
    return tuple(
        item if isinstance(item, Rule) else _parse_one(item, index, table, noun, context)
        for index, item in enumerate(value)
    )


def _parse_one[R: Rule](
    item: Any, index: int, table: dict[str, type[R]], noun: str, context: dict[str, Any]
) -> Rule:
    if isinstance(item, str):
        item = {item: {}}
    if not isinstance(item, dict) or len(item) != 1:
        message = f"each {noun} is one 'name: value' pair; put a second {noun} on its own '- ' line"
        raise _problem(message, index)
    name, value = next(iter(item.items()))
    cls = table.get(str(name))
    if cls is None:
        message = f"there is no {noun} called {name!r}{near_miss(str(name), table)}"
        raise _problem(message, index, str(name))
    if isinstance(value, dict) or value is None or cls.model_fields:
        params = _params(cls, value)
    else:
        raise _problem(f"{noun} {name!r} takes no value", index, str(name))
    try:
        rule = cls.model_validate(params, context=context)
    except ValidationError as error:
        detail = error.errors()[0]
        inner, deeper = detail["loc"], detail.get("ctx", {}).get("path", ())
        where = f"{'.'.join(map(str, inner))}: " if inner else ""
        message = f"{name}: {where}{detail['msg']}"
        raise _problem(message, index, str(name), *inner, *deeper) from None
    rule._raw = {str(name): params}
    return rule


def _params(cls: type[Rule], value: Any) -> dict[str, Any]:
    """The fields of a rule. A bare value is its first field, and leaves the rest alone."""
    params = {} if value is None else value
    if not isinstance(params, dict):
        name, info = next(iter(cls.model_fields.items()))
        return {info.alias or name: params}
    if "of" in cls.model_fields and "of" not in params:
        return {"of": params}  # 'not: {flag: x}' is what everyone writes first.
    return params


def _book(info: ValidationInfo) -> RuleBook:
    context = info.context
    if not isinstance(context, dict) or not isinstance(context.get("rules"), RuleBook):
        raise TypeError("content must be validated with a RuleBook in the context")
    return cast(RuleBook, context["rules"])


Conditions = Annotated[
    tuple[Condition, ...],
    BeforeValidator(lambda value, info: _book(info).parse_conditions(value)),
    WithJsonSchema({"type": "array", "x-rules": "condition"}),
]
"""A field that holds conditions. Test them with ``passes``."""
Effects = Annotated[
    tuple[Effect, ...],
    BeforeValidator(lambda value, info: _book(info).parse_effects(value)),
    WithJsonSchema({"type": "array", "x-rules": "effect"}),
]
"""A field that holds effects. Apply them with ``run``."""


def passes(conditions: Iterable[Condition], ctx: RuleContext) -> bool:
    """Whether every condition holds. One that fails is noted, and does not hold."""
    return all(ctx.world.ask("condition", False, c.test, ctx) for c in conditions)


def run(effects: Iterable[Effect], ctx: RuleContext) -> None:
    """Apply effects in order."""
    for effect in effects:
        effect.apply(ctx)
