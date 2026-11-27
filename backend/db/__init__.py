"""Database access point. The engine is chosen by TRADE_HYDRA_DB_ENGINE (default 'sqlite'); the rest of the backend
imports only tx / init / IntegrityError / DatabaseError from here and never a driver."""
import os

from .base import Database


def _load() -> Database:
    engine = os.environ.get("TRADE_HYDRA_DB_ENGINE", "sqlite").lower()
    if engine == "sqlite":
        from .sqlite import SqliteDatabase
        return SqliteDatabase()
    raise RuntimeError(f"unsupported database engine '{engine}' (available: sqlite)")


database = _load()
tx = database.tx
init = database.init
IntegrityError = database.integrity_error
DatabaseError = database.database_error
