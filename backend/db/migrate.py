"""Versioned migrations. Files data/migrations/postgres/NNNN_name.sql are applied in name order, each once, inside one
transaction, and recorded in the schema_migrations table (version, checksum, applied_at). Applied files must not be edited
(a changed checksum only logs a warning); schema changes go into a new numbered file.
CLI (project root): python -m backend.db.migrate [status|up]"""
import hashlib, logging, re, sys

from ..strings import T

log = logging.getLogger("basisarbitrager.migrate")
_NAME = re.compile(r"^\d{4}_[A-Za-z0-9_]+$")


def files(db):
    """[(version, path)] sorted; refuses badly named files and duplicate numbers."""
    out = []
    for p in sorted(db.migrations.glob("*.sql")):
        if not _NAME.match(p.stem): raise RuntimeError(T.errors.migrations.badName.fill(name=p.name))
        out.append((p.stem, p))
    nums = [v[:4] for v, _ in out]
    if len(nums) != len(set(nums)): raise RuntimeError(T.errors.migrations.duplicateNumber.fill(folder=db.migrations))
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
            if done[v] != s: log.warning(T.log.migration.edited, v)
        else: todo.append((v, s, sql))
    if not todo: return []
    for v, s, sql in todo:
        db.apply(v, s, sql); log.info(T.log.migration.applied, v)
    return [v for v, _, _ in todo]


if __name__ == "__main__":
    from . import database
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        for v, st in status(database): print(f"{st:8} {v}")
    elif cmd == "up": print(T.log.migration.appliedList, run(database) or T.log.migration.nothingToDo)
    else: sys.exit(T.log.migration.usage)
