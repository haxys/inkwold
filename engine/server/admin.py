"""The administrator's view of the running world, and what they can do about it."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING

from engine.content.definitions import Area, read_time
from engine.content.yaml import dump_yaml
from engine.game import Game
from engine.inputs import Authorise, Broadcast, TurnClock
from engine.play.parsing.commands import command
from engine.server.accounts import unknown_role
from engine.server.turns import SessionTurn
from engine.server.vitals import status
from engine.store import Account
from engine.text import Line, strong, text
from engine.world.entity import Entity

if TYPE_CHECKING:
    from engine.server.host import Host


administering = partial(command, group="Administration", needs="admin", layer="session")
"""Marks a command for administrators."""


def _pairs(turn: SessionTurn, title: str, rows: list[tuple[str, str]]) -> None:
    turn.show(Line("admin", [strong(title)], "notice"))
    for label, value in rows:
        turn.show(Line("admin", [strong(f"{label}: "), text(value)]))


@administering(
    "admin",
    help="See how the world is running.",
    details="In the browser this opens a live view. Timings are the 50th, 95th and 99th "
    "percentiles of recent activity.",
)
def admin(turn: SessionTurn) -> None:
    data = status(turn.host)
    turn.session.watching = True
    turn.session.client.send({"t": "admin", "data": data, "open": True})
    _pairs(
        turn,
        data["game"],
        [
            ("Up", f"{data['uptime']} s; {data['clock']}; tick {data['tick']}"),
            ("Awake", ", ".join(f"{p['name']} ({p['at']})" for p in data["players"]) or "nobody"),
            ("World", f"{data['npcs']} NPCs, {data['entities']} entities"),
            ("Commands", " / ".join(f"{ms} ms" for ms in data["command_ms"])),
            ("Ticks", " / ".join(f"{ms} ms" for ms in data["tick_ms"])),
            ("Errors", f"{data['errors']}; {len(data['content_problems'])} content problems"),
        ],
    )


@administering(
    "admin close",
    help="Stop the live admin view.",
)
def admin_close(turn: SessionTurn) -> None:
    turn.session.watching = False
    turn.session.client.send({"t": "admin", "data": None})


@administering(
    "admin problems",
    help="List content problems and recent warnings.",
)
def admin_problems(turn: SessionTurn) -> None:
    problems = [str(p) for p in turn.host.problems] + list(turn.host.recent.records)
    for problem in problems[:40]:
        turn.tell(problem)
    if not problems:
        turn.tell("No problems.")


def _account(turn: SessionTurn, name: str) -> Account | None:
    account = turn.host.store.account(name)
    if account is None:
        turn.tell(f"There is no account called {name}.", "warning")
    return account


def _audit(turn: SessionTurn, action: str, detail: str) -> None:
    turn.host.store.audit(time.time(), turn.author.name, action, detail)


@administering(
    "admin grant",
    "{name:word} {grant:word}",
    help="Give someone a role: admin, builder:* or builder:<area>.",
    examples=["admin grant Ada builder:{area}"],
)
def admin_grant(turn: SessionTurn) -> None:
    account, grant = _account(turn, turn.text("name")), turn.text("grant").lower()
    if account is None:
        return
    wrong = unknown_role(grant, turn.world.content.all(Area))
    if wrong:
        turn.tell(wrong)
        return
    turn.host.set_grants(account, [*account.grants, grant])
    _audit(turn, "grant", f"{account.display} {grant}")
    turn.tell(f"{account.display} now has: {', '.join(account.grants)}.", "notice")


@administering(
    "admin revoke",
    "{name:word} {grant:word}",
    help="Take a role away.",
)
def admin_revoke(turn: SessionTurn) -> None:
    account, grant = _account(turn, turn.text("name")), turn.text("grant").lower()
    if account is None:
        return
    if grant == "admin" and account.name == turn.session.account_name:
        turn.tell("You can't remove your own admin role; another administrator can.", "warning")
        return
    turn.host.set_grants(account, [g for g in account.grants if g != grant])
    _audit(turn, "revoke", f"{account.display} {grant}")
    turn.tell(f"{account.display} now has: {', '.join(account.grants) or 'no roles'}.", "notice")


@administering(
    "admin mute",
    "{name:word} {minutes:number}",
    help="Stop someone speaking for some world minutes. 0 lets them speak again.",
)
def admin_mute(turn: SessionTurn) -> None:
    account = _account(turn, turn.text("name"))
    if account:
        minutes = int(turn.args["minutes"])
        for player in turn.host.players_of(account):
            turn.host.submit(Authorise(player=player, mute_minutes=minutes))
        _audit(turn, "mute", f"{account.display} {minutes}")
        turn.tell("Done.")


@administering(
    "admin kick",
    "{name:word}",
    help="Disconnect someone.",
)
def admin_kick(turn: SessionTurn) -> None:
    account = _account(turn, turn.text("name"))
    if account:
        _disconnect(turn.host, account, "An administrator disconnected you.")
        _audit(turn, "kick", account.display)
        turn.tell("Done.")


def _disconnect(host: Host, account: Account, words: str) -> None:
    session = host.session_of(account)
    if session:
        session.dismiss(words)


@administering(
    "admin ban",
    "{name:word}",
    help="Close an account.",
)
def admin_ban(turn: SessionTurn) -> None:
    _set_banned(turn, True)


@administering(
    "admin unban",
    "{name:word}",
    help="Reopen an account.",
)
def admin_unban(turn: SessionTurn) -> None:
    _set_banned(turn, False)


def _set_banned(turn: SessionTurn, banned: bool) -> None:
    account = _account(turn, turn.text("name"))
    if account is None:
        return
    if account.name == turn.session.account_name:
        turn.tell("You can't do that to yourself.", "warning")
        return
    account.banned = banned
    turn.host.store.save_account(account, time.time())
    if banned:
        turn.host.store.drop_tokens(account.name)
        _disconnect(turn.host, account, "This account has been closed.")
    _audit(turn, "ban" if banned else "unban", account.display)
    turn.tell("Done.")


@administering(
    "admin announce",
    "{words:words}",
    help="Speak to everyone, everywhere.",
)
def admin_announce(turn: SessionTurn) -> None:
    turn.host.submit(Broadcast(words=turn.text("words")))
    _audit(turn, "announce", turn.text("words"))


@administering(
    "admin clock",
    "{time:word}",
    help="Skip the shared world forward to a time of day.",
    details="Nothing happens in the hours skipped. People will be late for where they should be.",
    examples=["admin clock 06:00"],
)
def admin_clock(turn: SessionTurn) -> None:
    minute = read_time(turn.text("time"))
    if minute is None:
        turn.tell("Give a time such as 06:30 or 21:00.", "warning")
        return
    turn.host.submit(TurnClock(minute_of_day=minute))
    _audit(turn, "clock", turn.text("time"))
    turn.tell(f"It is now {turn.world.clock}.", "notice")


@administering(
    "admin audit",
    help="See what administrators have done.",
)
def admin_audit(turn: SessionTurn) -> None:
    rows = turn.host.store.audits()
    for at, who, action, detail in rows:
        when = datetime.fromtimestamp(at, UTC).strftime("%Y-%m-%d %H:%M")
        turn.tell(f"{when} {who} {action} {detail}")
    if not rows:
        turn.tell("Nothing yet.")


@administering(
    "admin inspect",
    "{thing:thing}",
    help="Show everything stored about something here.",
)
def admin_inspect(turn: SessionTurn) -> None:
    thing = turn.args["thing"]
    if not isinstance(thing, Entity):
        turn.tell("That's scenery; it has no state.")
        return
    for line in dump_yaml(thing.dump(turn.world.game.components)).splitlines()[:80]:
        turn.show(Line("code", [text(line)]))


def install(game: Game) -> None:
    for item in (
        admin, admin_close, admin_problems, admin_grant, admin_revoke, admin_mute, admin_kick,
        admin_ban, admin_unban, admin_announce, admin_clock, admin_audit, admin_inspect,
    ):  # fmt: skip
        game.add_command(item)
