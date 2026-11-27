"""SQLite engine: one file at data/database/arb.db, schema at data/migrations/sqlite/schema.sql.
Env overrides TRADE_HYDRA_DB / TRADE_HYDRA_SCHEMA point tests at a scratch copy."""
import os, sqlite3
from contextlib import contextmanager
from pathlib import Path

from .base import Database

ROOT = Path(__file__).resolve().parents[2]


class SqliteDatabase(Database):
    name = "sqlite"
    integrity_error = sqlite3.IntegrityError
    database_error = sqlite3.DatabaseError

    def __init__(self):
        self.path = Path(os.environ.get("TRADE_HYDRA_DB") or ROOT / "data" / "database" / "arb.db")
        self.schema = Path(os.environ.get("TRADE_HYDRA_SCHEMA") or ROOT / "data" / "migrations" / "sqlite" / "schema.sql")

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA foreign_keys=ON"); c.row_factory = sqlite3.Row
        try:
            yield c; c.commit()
        finally:
            c.close()

    def init(self):
        """CREATE ... IF NOT EXISTS only; use `python -m backend.db.apply_schema` to migrate an existing table."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx() as c: c.executescript(self.schema.read_text())
