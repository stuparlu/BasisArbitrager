"""The slice of a DB-API cursor the repositories use: fetchone, fetchall, iteration, rowcount, and lastrowid
(filled from RETURNING id by the adapter when an INSERT into a table with an integer id runs)."""


class BAPostgresCursor:
    def __init__(self, cursor, lastrowid=None): self._cursor, self.lastrowid = cursor, lastrowid
    rowcount = property(lambda self: self._cursor.rowcount)
    def fetchone(self): return self._cursor.fetchone()
    def fetchall(self): return self._cursor.fetchall()
    def __iter__(self): return iter(self._cursor)
