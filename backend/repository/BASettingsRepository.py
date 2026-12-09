"""Key/value settings (table `settings`, overrides only). `value(key)` is what the rest of the backend calls: typed, default when not
overridden, cached in memory and refreshed on every write (one backend process owns the database)."""
import threading

from .. import database
from ..database import tx
from ..entity import BY_KEY
from .BARepositoryUtil import now
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_lock, _cache = threading.Lock(), None


def _stored():
    global _cache
    with _lock:
        if _cache is None:
            with tx() as c: rows = {r[BAFieldConstants.KEY]: r[BAFieldConstants.VALUE] for r in c.execute(BASqlConstants.SELECT_SETTINGS)}
            _cache = {}
            for k, v in rows.items():
                if k not in BY_KEY: continue                                            # a setting that no longer exists
                try: _cache[k] = BY_KEY[k].parse(v)
                except ValueError: pass                                                 # hand-edited or out of range: the default is used instead
            database.set_max_connections(_cache.get(BASettingKeyConstants.DB_MAX_CONNECTIONS, BY_KEY[BASettingKeyConstants.DB_MAX_CONNECTIONS].default))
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
            if v == s.default: c.execute(BASqlConstants.DELETE_SETTINGS_BY_KEY, (k,))
            else: c.execute(BASqlConstants.INSERT_SETTINGS, (k, s.dump(v), now()))
    invalidate(); _stored()                                                    # reload now: db.max_connections resizes the connection gate at once


def reset(key):
    with tx() as c: c.execute(BASqlConstants.DELETE_SETTINGS_BY_KEY, (key,))
    invalidate(); _stored()
