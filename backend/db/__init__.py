"""Database access point. The engine is chosen by the environment variable DB_CONNECTION_TYPE ('sqlite' (default) or 'postgres');
the rest of the backend imports only tx / init / IntegrityError / DatabaseError from here and never a driver."""
import os

from .base import Database


def _load() -> Database:
    engine = os.environ.get("DB_CONNECTION_TYPE", "sqlite").strip().lower()
    if engine == "sqlite":
        from .sqlite import SqliteDatabase
        return SqliteDatabase()
    if engine == "postgres":
        from .postgres import PostgresDatabase
        return PostgresDatabase()
    raise RuntimeError(f"unsupported DB_CONNECTION_TYPE '{engine}' (available: sqlite, postgres)")


database = _load()
tx = database.tx
init = database.init
vacuum = database.vacuum
size = database.size
engine = database.name
applied = database.applied
IntegrityError = database.integrity_error
DatabaseError = database.database_error
