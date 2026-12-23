"""One player's vantage point, and the templates that depend on it."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from engine.text import Line, Span, Tone, article, capitalise, conjugate, mention, text
from engine.world import events as ev

if TYPE_CHECKING:
    from engine.world.entity import Entity
    from engine.world.world import World


_SLOT = re.compile(r"\{(?:(a|the) )?(\w+)('s)?(?: ([\w' ]+))?\}")
_PRONOUN_FORMS = {"they", "them", "their"}

type Narrator = Callable[[Any, View], Line | None]
"""``(event, view) -> line`` that the viewer reads, or None if it is nothing to them."""


class View:
    """One player's vantage point.

    A view keeps note of who a line depends on. ``mentioned`` holds everyone who would read it
    differently because it is about them. ``personal`` is set once a narrator looks at
    ``viewer`` itself, and then nothing can be assumed about how others would read it. When a
    narrator only needs to know whether someone is the reader, ``is_reader`` says so and keeps the
    line shareable.
    """

    __slots__ = ("_viewer", "mentioned", "personal", "world")

    def __init__(self, world: World, viewer: Entity) -> None:
        self.world = world
        self._viewer = viewer
        self.mentioned: set[str] = set()
        self.personal = False

    @property
    def viewer(self) -> Entity:
        """Whoever will read the line. Looking at them makes the line theirs alone."""
        self.personal = True
        return self._viewer

    def is_reader(self, id: str | None) -> bool:
        """Whether this is the id of whoever will read the line."""
        if id is None:
            return False
        self.mentioned.add(id)
        return id == self._viewer.id

    def ref(self, entity: Entity | str, determiner: str = "") -> list[Span]:
        """A mention of an entity that clients can make interactive."""
        found = self.world.get(entity) if isinstance(entity, str) else entity
        if found is None:
            return [text(self.world.name(entity))]
        if self.is_reader(found.id):
            return [text("you")]
        name = self.world.name(found)
        lead = ""
        if self.world.is_common(found):
            wanted = determiner or "the"
            lead = "the " if wanted == "the" else article(name)[: -len(name)]
        span = mention(name, found.id, found.kind)
        return [text(lead), span] if lead else [span]

    def phrase(self, template: str, **refs: Entity | str | list[Span]) -> list[Span]:
        """Fill in a template. See *Templates* below."""
        spans: list[Span] = []
        end = 0
        for match in _SLOT.finditer(template):
            spans.append(text(template[end : match.start()]))
            end = match.end()
            spans.extend(self._fill(match, refs))
        spans.append(text(template[end:]))
        return capitalise([s for s in spans if s["v"]])

    def _fill(self, match: re.Match[str], refs: dict[str, Entity | str | list[Span]]) -> list[Span]:
        determiner, key, possessive, verb = match.groups()
        value = refs[key]
        if isinstance(value, list):
            return value
        entity = self.world.get(value) if isinstance(value, str) else value
        if entity is None and isinstance(value, str) and "/" not in value:
            return [text(value)]
        you = entity is not None and self.is_reader(entity.id)
        if verb in _PRONOUN_FORMS:
            return [text(self._pronoun(entity, str(verb), you))]
        if possessive:
            return [text("your")] if you else [*self.ref(value, determiner or ""), text("’s")]
        spans = self.ref(value, determiner or "")
        if verb:
            spans.append(text(f" {verb if you else conjugate(verb)}"))
        return spans

    def _pronoun(self, entity: Entity | None, form: str, you: bool) -> str:
        if you:
            return "your" if form == "their" else "you"
        if entity is None:
            return form
        forms = self.world.pronouns(entity)
        return {"they": forms.subject, "them": forms.object, "their": forms.possessive}[form]

    def line(
        self,
        event: ev.Event,
        template: str,
        tone: Tone = "plain",
        /,
        **refs: Entity | str | list[Span],
    ) -> Line:
        """A line for this event, from a template. ``{actor}`` is the event's own, unless given."""
        refs.setdefault("actor", event.actor or "")
        return Line(event.kind, self.phrase(template, **refs), tone, event.data())
