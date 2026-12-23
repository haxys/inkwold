"""Who may be whom: names, passwords, resume tokens and rate limits."""

from __future__ import annotations

import asyncio
import hashlib
import re
import secrets
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from engine.store import Account, Store

NAME = re.compile(r"(?=.{2,16}$)[A-Za-z]+(?:['-][A-Za-z]+)*")


RESERVED = {"you", "someone", "something", "admin", "system", "world", "me", "all", "everyone"}
TOKEN_DAYS = 60
MIN_PASSWORD, MAX_PASSWORD = 8, 200


def unknown_role(role: str, areas: Iterable[str]) -> str:
    """Why this is not a role that can be given, or nothing if it is."""
    known = sorted(areas)
    if role in ("admin", "builder:*", *(f"builder:{area}" for area in known)):
        return ""
    return f"Roles are admin, builder:* and builder: with one of {', '.join(known)}."


class TurnedAway(Exception):
    """An expected refusal, worded for the person who hit it."""


class Bucket:
    """A token bucket: ``burst`` at once, refilled at ``rate`` per second."""

    __slots__ = ("burst", "level", "rate", "then")

    def __init__(self, rate: float, burst: float) -> None:
        self.rate, self.burst = rate, burst
        self.level, self.then = burst, time.monotonic()

    def take(self, amount: float = 1) -> bool:
        now = time.monotonic()
        self.level = min(self.burst, self.level + (now - self.then) * self.rate)
        self.then = now
        if self.level < amount:
            return False
        self.level -= amount
        return True


class Limiter:
    """One bucket per key, forgetting the least recently seen beyond ``size`` keys."""

    def __init__(self, rate: float, burst: float, size: int = 10_000) -> None:
        self.rate, self.burst, self.size = rate, burst, size
        self._buckets: OrderedDict[str, Bucket] = OrderedDict()

    def take(self, key: str) -> bool:
        bucket = self._buckets.pop(key, None) or Bucket(self.rate, self.burst)
        self._buckets[key] = bucket
        if len(self._buckets) > self.size:
            self._buckets.popitem(last=False)
        return bucket.take()


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Accounts:
    def __init__(
        self,
        store: Store,
        characters: Callable[[], Iterable[str]],
        commands: Callable[[], Iterable[str]] = lambda: (),
    ) -> None:
        self.store = store
        self._commands = commands
        """The words that do something, which people type before they have said who they are."""
        self._characters = characters
        """The names of everyone in the world who is not a player."""
        self._hasher = PasswordHasher()
        self._decoy = self._hasher.hash(secrets.token_hex(8))
        self._busy = asyncio.Semaphore(2)

    def check_name(self, name: str) -> str:
        name = name.strip()
        if not NAME.fullmatch(name):
            raise TurnedAway("Names are 2 to 16 letters. A - or ' may go between two of them.")
        if name.casefold() in self._commands():
            raise TurnedAway(
                f"“{name}” is something you can do once you are in. Say what to call you first."
            )
        # Any word of a character's name is a way to address them, so no word of it is free.
        spoken = " ".join(self._characters()).casefold()
        if name.casefold() in RESERVED | set(re.findall(r"[\w'-]+", spoken)):
            raise TurnedAway("That name belongs to someone else. Try another.")
        return name[0].upper() + name[1:]

    def needs_password(self, name: str) -> bool:
        """Whether this name is somebody's already, and can be come back to with a password."""
        account = self.store.account(name.strip())
        if account is None:
            return False
        if not account.password:
            raise TurnedAway(
                "That name is taken, and no password was ever set for it. If it is yours, go "
                "back to the browser you began in. Otherwise choose another."
            )
        return True

    async def create(self, name: str, password: str = "") -> Account:
        name = self.check_name(name)
        hashed = await self._hash(password) if password else None
        if not self.store.is_free(name):
            raise TurnedAway("That name is taken. If it is yours, give its password.")
        account = Account(name.casefold(), name, hashed)
        self.store.save_account(account, time.time())
        self.store.play(account, name, time.time())
        return account

    def add_character(self, account: Account, name: str, most: int) -> str:
        """Put one more character on an account. Returns the name as it will be written."""
        if len(self.store.characters(account)) >= most:
            raise TurnedAway(f"You have {most} characters, which is as many as you can.")
        name = self.check_name(name)
        if not self.store.is_free(name, account):
            raise TurnedAway("That name is taken.")
        self.store.play(account, name, time.time())
        return name

    async def sign_in(self, name: str, password: str) -> Account:
        """Whose account this is, by the name of any character on it."""
        account = self.store.account(name.strip())
        # Always do the work, so timing does not reveal which names exist.
        hashed = account.password if account and account.password else self._decoy
        good = await self._verify(hashed, password)
        if account is None or not account.password or not good:
            raise TurnedAway("That name and password don't match.")
        self.check_welcome(account)
        return account

    @staticmethod
    def check_welcome(account: Account) -> None:
        if account.banned:
            raise TurnedAway("This account has been closed by an administrator.")

    async def set_password(self, account: Account, password: str) -> None:
        account.password = await self._hash(password)
        self.store.save_account(account, time.time())
        self.store.drop_tokens(account.name)

    def issue_token(self, account: Account) -> str:
        token = secrets.token_urlsafe(32)
        self.store.add_token(fingerprint(token), account.name, time.time())
        return token

    def resume(self, token: str) -> Account:
        oldest = time.time() - TOKEN_DAYS * 86_400
        account = self.store.token_account(fingerprint(token), oldest) if token else None
        if account is None:
            raise TurnedAway("That session has expired.")
        self.check_welcome(account)
        return account

    async def _hash(self, password: str) -> str:
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            raise TurnedAway(f"Use a password of at least {MIN_PASSWORD} characters.")
        async with self._busy:
            return await asyncio.to_thread(self._hasher.hash, password)

    async def _verify(self, hashed: str, password: str) -> bool:
        async with self._busy:
            try:
                return await asyncio.to_thread(self._hasher.verify, hashed, password[:MAX_PASSWORD])
            except VerificationError, InvalidHashError:
                return False
