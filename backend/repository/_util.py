import time


def now():
    return int(time.time() * 1000)


def need(c, table, rid, what):
    """Row `rid` of `table` or LookupError."""
    r = c.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    if not r: raise LookupError(f"{what} {rid} not found")
    return r


def readable(e):
    """Constraint/trigger failures from the schema (either engine) -> readable ValueError (the controller layer turns it into a 400)."""
    code = getattr(e, "sqlstate", None)                    # PostgreSQL: SQLSTATE; SQLite has none and puts the reason in the message
    if code == "23505": return ValueError(f"duplicate: {getattr(e.diag, 'constraint_name', None) or 'unique constraint'}")
    if code == "23514": return ValueError(f"invalid value: {e.diag.constraint_name}" if e.diag.constraint_name else e.diag.message_primary)
    if code == "23503": return ValueError("references a row that does not exist")
    if code: return ValueError(e.diag.message_primary or str(e))
    return ValueError(str(e).replace("UNIQUE constraint failed: ", "duplicate: ").replace("CHECK constraint failed: ", "invalid value: ").replace("FOREIGN KEY constraint failed", "references a row that does not exist"))
