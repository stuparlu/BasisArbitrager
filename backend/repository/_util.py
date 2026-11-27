import time


def now():
    return int(time.time() * 1000)


def need(c, table, rid, what):
    """Row `rid` of `table` or LookupError."""
    r = c.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    if not r: raise LookupError(f"{what} {rid} not found")
    return r


def readable(e):
    """Constraint/trigger failures from the schema -> readable ValueError (the controller layer turns it into a 400)."""
    return ValueError(str(e).replace("UNIQUE constraint failed: ", "duplicate: ").replace("CHECK constraint failed: ", "invalid value: ").replace("FOREIGN KEY constraint failed", "references a row that does not exist"))
