"""The guided form for plain terminals: the same fields as the browser editor, one by one."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from engine.content.yaml import dump_yaml
from engine.studio.author import Rejected
from engine.studio.forms import Field, form_for
from engine.text import Line, strong, text

if TYPE_CHECKING:
    from engine.server.session import Session


class Wizard:
    """Asks for each field of a definition in turn, then drafts it."""

    def __init__(self, session: Session, type: str, id: str, raw: dict[str, Any]) -> None:
        self.session = session
        self.type, self.id = type, id
        self.raw = raw
        self.fields = form_for(session.host.content.types.by_name[type].model)
        self.base = session.host.studio.base(session.author, type, id)
        self.position = 0
        self.done: Callable[[], None] | None = None

    def begin(self) -> None:
        self._say(
            f"Editing {self.type} {self.id}. Press Enter to keep a value, “-” to clear it, “?” for "
            "help, “back” to go back, “done” to save, or “cancel”."
        )
        self._ask()

    def _say(self, words: str, tone: Any = "plain") -> None:
        self.session.show(Line("form", [text(words)], tone))

    @property
    def field(self) -> Field:
        return self.fields[self.position]

    def _ask(self) -> None:
        field = self.field
        current = self.raw.get(field.name)
        shown = "" if current is None else dump_yaml({field.name: current}).strip()
        mark = " (required)" if field.required else ""
        self.session.show(
            Line("form", [strong(f"{field.name}{mark}"), text(f" — {self._kind(field)}")])
        )
        for line in shown.splitlines():
            self.session.show(Line("code", [text(line)]))

    @staticmethod
    def _kind(field: Field) -> str:
        if field.widget == "choice":
            return "one of " + ", ".join(map(str, field.choices))
        if field.widget == "ref":
            return f"the id of a {field.ref}"
        if field.widget == "rules":
            return f"{field.ref}s, as YAML; see “build rules”"
        kinds = {
            "text": "text",
            "long": "text",
            "prose": "text",
            "number": "a number",
            "flag": "yes or no",
            "list": "a list, as [a, b]",
            "map": "names and values, as {name: value}",
            "group": "fields, as {name: value}",
        }
        return kinds.get(field.widget, "YAML")

    def answer(self, words: str) -> None:
        field = self.field
        if words == "cancel":
            self.session.wizard = None
            self._say("Nothing was changed.")
        elif words == "done":
            self._save()
        elif words == "?":
            self._say(field.help or "No more is known about this one.")
        elif words == "back":
            self.position = max(0, self.position - 1)
            self._ask()
        else:
            if words == "-":
                self.raw.pop(field.name, None)
            elif words:
                try:
                    self.raw[field.name] = self._read(field, words)
                except Rejected as refusal:
                    self._say(str(refusal), "warning")
                    return
            self.position += 1
            if self.position == len(self.fields):
                self._save()
            else:
                self._ask()

    def _read(self, field: Field, words: str) -> Any:
        if field.widget == "flag":
            if words.lower() in ("yes", "y", "true", "on"):
                return True
            if words.lower() in ("no", "n", "false", "off"):
                return False
            raise Rejected("Type yes or no, or press Enter to leave it as it is.")
        return self.session.host.studio.parse_value(self.type, field.name, words)

    def _save(self) -> None:
        self.session.wizard = None
        studio = self.session.host.studio
        studio.put(self.session.author, self.type, self.id, self.raw, self.base)
        _, problems = studio.definition(self.session.author, self.type, self.id)
        self._say("Saved as a draft. “build publish” makes it live.", "notice")
        for problem in problems:
            self._say(f"{problem.where}: {problem.message}", "warning")
