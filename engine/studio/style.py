"""Keeping the way people wrote things, when a form writes them back in full."""

from __future__ import annotations

from typing import Any

from engine.content.rules import Rule, RuleBook


def kept(old: Any, new: Any, book: RuleBook) -> Any:
    """``new``, written the way ``old`` was wherever the two mean the same.

    Forms write everything in full and in the schema's order. People don't, and their files
    should change only where they changed something.
    """
    if _spelt(old, book) == _spelt(new, book):
        return old
    if not isinstance(old, (dict, list)) and isinstance(new, dict) and list(new.values()) == [old]:
        return old  # A part with one field filled in may be written as just that.
    if isinstance(new, list) and len(new) == 1 and not isinstance(old, list):
        return old if kept(old, new[0], book) == old else new
    if isinstance(old, dict) and isinstance(new, dict):
        out = {}
        for name, value in old.items():
            if name in new:
                out[name] = kept(value, new[name], book)
            elif value in ([], {}, ""):
                out[name] = value  # Forms leave out what is empty.
        return out | {name: value for name, value in new.items() if name not in old}
    if isinstance(old, list) and isinstance(new, list):
        if len(old) == len(new):
            return [kept(a, b, book) for a, b in zip(old, new, strict=True)]
        return [next((o for o in old if kept(o, value, book) == o), value) for value in new]
    return new


def _spelt(value: Any, book: RuleBook) -> Any:
    """Authored data with its short forms written out, so that equal meanings compare equal."""
    if isinstance(value, (list, tuple)):
        items = [_spelt(item, book) for item in value]
        return items[0] if len(items) == 1 else items
    if not isinstance(value, dict):
        return _named(value, {}) if value in _rules(book) else (type(value).__name__, value)
    if len(value) == 1:
        name, given = next(iter(value.items()))
        if name in _rules(book):
            fields = _rules(book)[name].model_fields
            if "of" in fields and not (isinstance(given, dict) and "of" in given):
                given = {"of": given}
            elif given is not None and not isinstance(given, dict) and fields:
                first, info = next(iter(fields.items()))
                given = {info.alias or first: given}
            if given is None or isinstance(given, dict):
                return _named(name, {k: _spelt(v, book) for k, v in (given or {}).items()})
            # Otherwise it only shares its name with a rule, as a number to lend might.
        if name == "text":
            return _spelt(given, book)  # A passage with no conditions is just its text.
    return {k: _spelt(v, book) for k, v in value.items()}


def _named(name: str, given: dict[str, Any]) -> tuple[str, str, dict[str, Any]]:
    return ("rule", name, given)


def _rules(book: RuleBook) -> dict[str, type[Rule]]:
    return {**book.conditions, **book.effects}
