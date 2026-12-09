"""One row of a query: it reads like a tuple and like a dict (row[0], row['col'], row.keys(), dict(row)).
The factory is handed to psycopg as its row_factory, so every row of every query of the driver comes back as this type."""


class BAPostgresRow(tuple):
    """A row that reads like a tuple and like a dict: row[0], row['col'], row.keys(), dict(row)."""
    _names: tuple

    def __new__(cls, names, values):
        row = super().__new__(cls, values); row._names = names; return row
    def __getitem__(self, key): return super().__getitem__(self._names.index(key) if isinstance(key, str) else key)
    def keys(self): return list(self._names)

    @classmethod
    def factory(cls, cursor):
        """psycopg row_factory: called once per query with the driver cursor, returns the callable that builds each row."""
        names = tuple(description.name for description in cursor.description) if cursor.description else ()
        return lambda values: cls(names, values)
