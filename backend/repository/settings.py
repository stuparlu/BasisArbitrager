"""Key/value settings (table `settings`, overrides only). `value(key)` is what the rest of the backend calls: typed, default when not
overridden, cached in memory and refreshed on every write (one backend process owns the database)."""
import threading

from .. import db
from ..db import tx
from ..entity import BY_KEY
from ._util import now

_lock, _cache = threading.Lock(), None


def _stored():
    global _cache
    with _lock:
        if _cache is None:
            with tx() as c: rows = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}
            _cache = {}
            for k, v in rows.items():
                if k not in BY_KEY: continue                                            # a setting that no longer exists
                try: _cache[k] = BY_KEY[k].parse(v)
                except ValueError: pass                                                 # hand-edited or out of range: the default is used instead
            db.set_max_connections(_cache.get("db.max_connections", BY_KEY["db.max_connections"].default))
        return _cache


def invalidate():
    global _cache
    with _lock: _cache = None


def value(key):
    """Typed value of a registered setting (override or default). KeyError for an unknown key."""
    return _stored().get(key, BY_KEY[key].default)


def overridden(): return dict(_stored())


def set_many(typed):
    """{key: typed value} -> one transaction (all or nothing). A value equal to the default removes the override."""
    with tx() as c:
        for k, v in typed.items():
            s = BY_KEY[k]
            if v == s.default: c.execute("DELETE FROM settings WHERE key=?", (k,))
            else: c.execute("INSERT INTO settings(key, value, updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at", (k, s.dump(v), now()))
    invalidate(); _stored()                                                    # reload now: db.max_connections resizes the connection gate at once


def reset(key):
    with tx() as c: c.execute("DELETE FROM settings WHERE key=?", (key,))
    invalidate(); _stored()
