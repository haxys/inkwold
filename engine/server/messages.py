"""What a client may say, and how much of it."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter

from engine.play.parsing.parser import MAX_INPUT, MAX_LINE

MAX_MESSAGE = 8_000
MAX_BUILDER_MESSAGE = 200_000


class Hello(BaseModel):
    """Opens a connection, resuming an earlier session when a token is given."""

    t: Literal["hello"]
    token: str = Field(default="", max_length=200)
    seen: int = 0


class Start(BaseModel):
    """Begin as someone new, or sign in when a password is given for an existing name."""

    t: Literal["start"]
    name: str = Field(max_length=40)
    password: str = Field(default="", max_length=200)


class Typed(BaseModel):
    t: Literal["line"]
    text: str = Field(max_length=MAX_LINE)


class Redraw(BaseModel):
    """Ask for the sheet that is open again, with the command that shows it. Nobody typed this."""

    t: Literal["redraw"]
    text: str = Field(max_length=MAX_INPUT)


class Complete(BaseModel):
    t: Literal["complete"]
    text: str = Field(max_length=MAX_LINE)


class Password(BaseModel):
    t: Literal["password"]
    password: str = Field(max_length=200)


class SaveForm(BaseModel):
    """A filled-in editor form."""

    t: Literal["form"]
    type: str = Field(max_length=40)
    id: str = Field(max_length=100)
    base: str = Field(default="", max_length=40)
    """The version the form was opened with."""
    raw: dict[str, Any] | None = None
    yaml: str = ""
    """The same definition written as text, for builders who prefer it."""


Message = Annotated[
    Hello | Start | Typed | Redraw | Complete | Password | SaveForm, Field(discriminator="t")
]
MESSAGES: TypeAdapter[Any] = TypeAdapter(Message)
