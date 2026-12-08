"""Offline SQLite reference for synthetic memory lifecycle, not an authenticated service."""
from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3

OWNERS = frozenset({"fictional-A", "fictional-B"})
FIELDS = {
    "reply_detail": frozenset({"concise", "standard"}),
    "food_preference": frozenset({"avoid-soy", "avoid-egg"}),
}


class StaleVersion(ValueError):
    """Caller must reload; do not revive the previous value."""


@dataclass(frozen=True)
class Entry:
    field: str
    value: str | None
    revision: int
    updated_at: str


class FictionalProfileStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS demo_memory (
              owner TEXT NOT NULL CHECK(owner IN ('fictional-A','fictional-B')),
              field TEXT NOT NULL CHECK(field IN ('reply_detail','food_preference')),
              value TEXT,
              revision INTEGER NOT NULL CHECK(revision > 0),
              updated_at TEXT NOT NULL,
              PRIMARY KEY(owner,field),
              CHECK(value IS NULL OR
                    (field='reply_detail' AND value IN ('concise','standard')) OR
                    (field='food_preference' AND value IN ('avoid-soy','avoid-egg')))
            )
        """)

    @staticmethod
    def _owner(owner: str) -> None:
        if type(owner) is not str or owner not in OWNERS:
            raise ValueError("Only fixed fictional profiles are permitted")

    def effective(self, owner: str) -> dict[str, str]:
        self._owner(owner)
        return dict(self.db.execute(
            "SELECT field,value FROM demo_memory WHERE owner=? AND value IS NOT NULL", (owner,),
        ))

    def slot(self, owner: str, field: str) -> Entry | None:
        self._owner(owner)
        if type(field) is not str or field not in FIELDS:
            raise ValueError("Invalid field")
        row = self.db.execute(
            "SELECT field,value,revision,updated_at FROM demo_memory WHERE owner=? AND field=?",
            (owner, field),
        ).fetchone()
        return Entry(*row) if row else None

    def change(self, owner: str, field: str, value: str | None, *, expected_revision: int, confirmed: bool) -> Entry:
        self._owner(owner)
        if type(field) is not str or field not in FIELDS:
            raise ValueError("Invalid field")
        if value is not None and (type(value) is not str or value not in FIELDS[field]):
            raise ValueError("Not an allowlisted fictional preference")
        if type(expected_revision) is not int or expected_revision < 0 or confirmed is not True:
            raise ValueError("A current revision and explicit confirmation are required")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            previous = self.slot(owner, field)
            if expected_revision != (previous.revision if previous else 0):
                raise StaleVersion("Reload before changing this preference")
            if previous and previous.value == value:
                return previous
            stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            revision = expected_revision + 1
            self.db.execute("""
                INSERT INTO demo_memory(owner,field,value,revision,updated_at) VALUES(?,?,?,?,?)
                ON CONFLICT(owner,field) DO UPDATE SET
                    value=excluded.value,revision=excluded.revision,updated_at=excluded.updated_at
            """, (owner, field, value, revision, stamp))
            return Entry(field, value, revision, stamp)
