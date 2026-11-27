"""Contract every database engine implements. Repositories only talk to this (tx, IntegrityError, DatabaseError),
so adding an engine means adding one module here plus its schema in data/migrations/<engine>/schema.sql."""
from abc import ABC, abstractmethod
from contextlib import AbstractContextManager


class Database(ABC):
    name: str                      # engine id, also the folder name under data/migrations/
    integrity_error: type[Exception]          # constraint / foreign-key / trigger failures
    database_error: type[Exception]           # any other driver error

    @abstractmethod
    def tx(self) -> AbstractContextManager:
        """Context manager yielding a connection whose rows support row['col'] access; commits on success, always closes."""

    @abstractmethod
    def init(self) -> None:
        """Create the database and any missing tables from the engine's schema file."""
