"""The dialect adapter of the database layer: it makes the psycopg connection of the UNIX socket speak the dialect the
repositories are written in — '?' placeholders instead of '%s', and an INSERT into a table with an integer id gets
RETURNING id appended, so cursor.lastrowid is filled the way the repositories expect."""
import re

from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants
from .BAPostgresCursor import BAPostgresCursor


class BAPostgresAdapter:
    """The slice of a DB-API connection the repositories use: execute(sql, params) with '?' placeholders, cursor.lastrowid, rowcount."""

    INSERT = re.compile(BAPatternConstants.INSERT_TABLE_PATTERN, re.I)

    def __init__(self, raw, id_tables): self.raw, self._id_tables = raw, id_tables

    @staticmethod
    def placeholders(sql):
        """'?' -> '%s' outside string literals; a literal '%' is doubled because the driver formats the query."""
        out, in_literal = [], False
        for character in sql:
            if character == BAPatternConstants.APOSTROPHE: in_literal = not in_literal
            out.append(BAPatternConstants.PERCENT_ESCAPED if character == BAPatternConstants.PERCENT else BAPatternConstants.PRINTF_STRING if character == BAPatternConstants.SQL_PLACEHOLDER and not in_literal else character)
        return BAPatternConstants.EMPTY.join(out)

    def execute(self, sql, params=()):
        insert = self.INSERT.match(sql)
        returning = bool(insert and insert.group(1).lower() in self._id_tables() and BAFieldConstants.RETURNING not in sql.lower())    # cursor.lastrowid
        query = (self.placeholders(sql) if params else sql) + (BASqlConstants.RETURNING if returning else BAPatternConstants.EMPTY)
        cursor = self.raw.execute(query, tuple(params) if params else None)
        lastrowid = None
        if returning:
            row = cursor.fetchone(); lastrowid = row[0] if row else None
        return BAPostgresCursor(cursor, lastrowid)
