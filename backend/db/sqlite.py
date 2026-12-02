"""SQLite engine: one file (default data/database/arb.db), migrations in data/migrations/sqlite/.
Env: BASISARBITRAGER_DB = database file, BASISARBITRAGER_MIGRATIONS = migrations root, BASISARBITRAGER_BACKUPS = backup folder (default data/db_backups)."""
import os, shutil, sqlite3, time
from contextlib import contextmanager
from pathlib import Path

from .base import ROOT, Database

_TABLE = "CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at BIGINT NOT NULL)"


class SqliteDatabase(Database):
    name = "sqlite"
    integrity_error = sqlite3.IntegrityError
    database_error = sqlite3.DatabaseError

    def __init__(self):
        super().__init__()
        self.path = Path(os.environ.get("BASISARBITRAGER_DB") or ROOT / "data" / "database" / "arb.db")
        self.backups = Path(os.environ.get("BASISARBITRAGER_BACKUPS") or ROOT / "data" / "db_backups")

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.execute("PRAGMA foreign_keys=ON"); c.row_factory = sqlite3.Row
        try:
            yield c; c.commit()
        finally:
            c.close()

    def applied(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx() as c:
            c.execute(_TABLE)
            return {r["version"]: r["checksum"] for r in c.execute("SELECT version, checksum FROM schema_migrations")}

    def apply(self, version, checksum, sql):
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)      # autocommit: the script carries its own BEGIN/COMMIT
        try:
            c.executescript(f"BEGIN;\n{sql}\n;\nINSERT INTO schema_migrations(version, checksum, applied_at) VALUES('{version}', '{checksum}', {int(time.time() * 1000)});\nCOMMIT;")
        except Exception:
            if c.in_transaction: c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def vacuum(self):
        c = sqlite3.connect(self.path, timeout=60, isolation_level=None)
        try: c.execute("VACUUM")
        finally: c.close()

    def size(self): return self.path.stat().st_size if self.path.exists() else 0

    def backup(self):
        if self.path.exists() and self.path.stat().st_size:
            self.backups.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.path, self.backups / f"{self.path.name}.{int(time.time())}.bak")
