"""PostgreSQL over a UNIX SOCKET (no TCP), migrations in data/migrations/postgres/.
Env: DB_SOCKET_DIR (default /run/basisarbitrager-db), DB_PORT (5432, only names the socket file), DB_NAME (basisarbitrager), DB_USER (basisarbitrager, peer auth),
BASISARBITRAGER_MIGRATIONS (migrations root, default data/migrations), DB_CONNECT_WAIT_S (how long start-up waits for the server).
The repositories are written with '?' placeholders and rows that read like dicts and tuples; BAPostgresAdapter adapts both to the driver."""
import os, time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.types.string import TextLoader

from .BADatabaseGate import BADatabaseGate
from .BAPostgresAdapter import BAPostgresAdapter
from .BAPostgresRow import BAPostgresRow
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.literals.BADatabaseLiterals import BADatabaseLiterals

ROOT = Path(__file__).resolve().parents[2]

_CREATE_TABLE = BASqlConstants.CREATE_EXISTS


class BAPostgresUnixDriver:
    name = BAFieldConstants.POSTGRES
    integrity_error = psycopg.IntegrityError          # constraint / foreign-key / trigger failures
    database_error = psycopg.DatabaseError            # any other driver error

    def __init__(self):
        self.migrations = Path(os.environ.get(BAEnvironmentConstants.MIGRATIONS_DIR) or ROOT / BAFieldConstants.DATA / BAFieldConstants.MIGRATIONS) / self.name
        self.conninfo = dict(host=os.environ.get(BAEnvironmentConstants.DB_SOCKET_DIR, BAEnvironmentConstants.DEFAULT_DB_SOCKET_DIR), port=int(os.environ.get(BAEnvironmentConstants.DB_PORT, BAEnvironmentConstants.DEFAULT_DB_PORT)),
                             dbname=os.environ.get(BAEnvironmentConstants.DB_NAME, BAFieldConstants.BASISARBITRAGER), user=os.environ.get(BAEnvironmentConstants.DB_USER, BAFieldConstants.BASISARBITRAGER), connect_timeout=BADatabaseLiterals.CONNECT_TIMEOUT_S)
        self._ids = None
        self.gate = BADatabaseGate()

    def _connect(self):
        connection = psycopg.connect(**self.conninfo, cursor_factory=psycopg.ClientCursor, row_factory=BAPostgresRow.factory)   # client-side binding: '? IS NULL' works untyped
        connection.adapters.register_loader(BAVocabularyConstants.TYPE_JSONB, TextLoader)          # JSON array columns come back as text
        return connection

    def _id_tables(self):
        """Tables that have an integer `id` column (INSERT into them gets RETURNING id to fill cursor.lastrowid)."""
        if self._ids is None:
            with self._connect() as connection:
                self._ids = {row[0] for row in connection.execute(BASqlConstants.SELECT_INFORMATION_SCHEMA_FILTERED)}
        return self._ids

    def vacuum(self):
        connection = self._connect()
        try:
            connection.autocommit = True
            connection.execute(BASqlConstants.VACUUM)
        finally: connection.close()

    def size(self):
        with self.tx() as connection: return int(connection.execute(BASqlConstants.SELECT_2).fetchone()[0])

    @contextmanager
    def tx(self):
        with self.gate.hold():
            raw = self._connect()
            try:
                yield BAPostgresAdapter(raw, self._id_tables); raw.commit()
            finally:
                raw.close()

    def init(self):
        """The server may still be starting (separate container): retry the connection for up to DB_CONNECT_WAIT_S seconds."""
        deadline = time.time() + float(os.environ.get(BAEnvironmentConstants.DB_CONNECT_WAIT_S, BAPatternConstants.THIRTY))
        while True:
            try: self._connect().close(); break
            except psycopg.OperationalError:
                if time.time() > deadline: raise
                time.sleep(BADatabaseLiterals.CONNECT_RETRY_S)
        from . import BADatabaseMigration
        return BADatabaseMigration.run(self)

    def applied(self):
        with self.tx() as connection:
            connection.execute(_CREATE_TABLE)
            return {row[BAFieldConstants.VERSION]: row[BAFieldConstants.CHECKSUM] for row in connection.execute(BASqlConstants.SELECT_SCHEMA_MIGRATIONS)}

    def apply(self, version, checksum, sql):
        with self._connect() as connection:                                # one transaction: commits on success, rolls back on error
            connection.execute(BASqlConstants.SELECT)     # two backends starting together apply a migration once
            if connection.execute(BASqlConstants.SELECT_SCHEMA_MIGRATIONS_FILTERED, (version,)).fetchone(): return
            connection.execute(sql)                                        # whole script, several statements, no parameters
            connection.execute(BASqlConstants.INSERT_SCHEMA_MIGRATIONS, (version, checksum, int(time.time() * 1000)))
        self._ids = None
