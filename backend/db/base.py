"""Contract every database engine implements. Repositories only talk to this (tx, IntegrityError, DatabaseError),
so adding an engine means adding one module here plus its migrations in data/migrations/<engine>/NNNN_name.sql."""
import os
from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Database(ABC):
    name: str                      # engine id, also the folder name under data/migrations/
    integrity_error: type[Exception]          # constraint / foreign-key / trigger failures
    database_error: type[Exception]           # any other driver error

    def __init__(self):
        self.migrations = Path(os.environ.get("BASISARBITRAGER_MIGRATIONS") or ROOT / "data" / "migrations") / self.name

    @abstractmethod
    def tx(self) -> AbstractContextManager:
        """Context manager yielding a connection with execute(sql, params) using '?' placeholders, rows that support
        row['col'], row[0] and dict(row), cursor.lastrowid / rowcount; commits on success, always closes."""

    @abstractmethod
    def applied(self) -> dict[str, str]:
        """{version: checksum} of the migrations already applied; creates the schema_migrations table when missing."""

    @abstractmethod
    def apply(self, version: str, checksum: str, sql: str) -> None:
        """Run one migration script and record it in schema_migrations, atomically (all or nothing)."""

    def backup(self) -> None:
        """Called before pending migrations are applied. File databases copy the file; server databases do nothing."""

    def vacuum(self) -> None:
        """Give freed space back / refresh statistics. Must run outside a transaction."""

    def size(self) -> int | None:
        """Database size in bytes, when the engine can tell."""
        return None

    def init(self) -> list[str]:
        """Apply every pending migration (idempotent). Returns the versions applied."""
        from . import migrate
        return migrate.run(self)
