"""Versioned migrations. Files data/migrations/<engine>/NNNN_name.sql are applied in name order, each once, inside one
transaction, and recorded in the schema_migrations table (version, checksum, applied_at). Applied files must not be edited
(a changed checksum only logs a warning); schema changes go into a new numbered file.
CLI (project root): python -m backend.db.migrate [status|up]   (engine from DB_CONNECTION_TYPE)"""
import hashlib, logging, re, sys

log = logging.getLogger("basisarbitrager.migrate")
_NAME = re.compile(r"^\d{4}_[A-Za-z0-9_]+$")


def files(db):
    """[(version, path)] sorted; refuses badly named files and duplicate numbers."""
    out = []
    for p in sorted(db.migrations.glob("*.sql")):
        if not _NAME.match(p.stem): raise RuntimeError(f"bad migration name '{p.name}' (expected 0001_description.sql)")
        out.append((p.stem, p))
    nums = [v[:4] for v, _ in out]
    if len(nums) != len(set(nums)): raise RuntimeError(f"duplicate migration number in {db.migrations}")
    return out


def checksum(text): return hashlib.sha256(text.encode()).hexdigest()


def status(db):
    """[(version, 'applied' | 'CHANGED' | 'pending')] for every migration file."""
    done, out = db.applied(), []
    for v, p in files(db):
        out.append((v, "pending" if v not in done else "applied" if done[v] == checksum(p.read_text()) else "CHANGED"))
    return out


def run(db):
    done, todo = db.applied(), []
    for v, p in files(db):
        sql = p.read_text(); s = checksum(sql)
        if v in done:
            if done[v] != s: log.warning("migration %s was edited after it was applied", v)
        else: todo.append((v, s, sql))
    if not todo: return []
    db.backup()
    for v, s, sql in todo:
        db.apply(v, s, sql); log.info("applied migration %s (%s)", v, db.name)
    return [v for v, _, _ in todo]


if __name__ == "__main__":
    from . import database
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        for v, st in status(database): print(f"{st:8} {v}")
    elif cmd == "up": print("applied:", run(database) or "nothing to do")
    else: sys.exit("usage: python -m backend.db.migrate [status|up]")
