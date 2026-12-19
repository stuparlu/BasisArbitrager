"""notifiers (the admin-added notification targets), their per-service config rows and the users' own entries.

The service config is plain key/value rows (like exchange_credentials), so a new notification service needs no migration.
Secret values stay in the database: the repository returns them; the service masks them before anything leaves the API.
"""
from ..database import IntegrityError, tx
from ..entity import Notifier, UserNotifier
from .BARepositoryUtil import need, now, readable
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_NOTIFIERS


def _configs(c):
    """{notifier_id: {config_key: config_value}} of every stored config row."""
    out = {}
    for r in c.execute(BASqlConstants.SELECT_NOTIFIER_CONFIG):
        out.setdefault(r[BAFieldConstants.NOTIFIER_ID], {})[r[BAFieldConstants.CONFIG_KEY]] = r[BAFieldConstants.CONFIG_VALUE]
    return out


def _notifier(row, configs):
    return Notifier.from_row(row, config=configs.get(row[BAFieldConstants.ID], {}))


def _entry(eid):
    with tx() as c: return UserNotifier.from_row(c.execute(BASqlConstants.SELECT_USER_NOTIFIERS_BY_ID, (eid,)).fetchone())


def list_all():
    """Every notifier with its config values and the count of distinct users that have an entry on it."""
    with tx() as c:
        configs = _configs(c)
        return [_notifier(r, configs) for r in c.execute(_SQL + BASqlConstants.ORDER_NOTIFIERS)]


def get(nid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_NOTIFIER, (nid,)).fetchone()
        return _notifier(r, _configs(c)) if r else None


def add(name, service, config):
    """One transaction: the notifier row, then one notifier_config row per config key."""
    with tx() as c:
        try: i = c.execute(BASqlConstants.INSERT_NOTIFIERS, (name, service, 1, now())).lastrowid
        except IntegrityError as e:
            if getattr(e, BAFieldConstants.SQLSTATE, None) == BADatabaseConstants.SQLSTATE_UNIQUE: raise BABadRequestError(BAErrorsConstants.errors.notifiers.exists, name=name)
            raise readable(e)
        for k, v in (config or {}).items():
            c.execute(BASqlConstants.INSERT_NOTIFIER_CONFIG_UPSERT, (i, k, v, now()))
    return get(i)


def update(nid, name=None, enabled=None):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_NOTIFIERS, nid)
        try:
            if name is not None: c.execute(BASqlConstants.UPDATE_NOTIFIERS_BY_ID_2, (name, nid))
            if enabled is not None: c.execute(BASqlConstants.UPDATE_NOTIFIERS_BY_ID, (int(bool(enabled)), nid))
        except IntegrityError as e:
            if getattr(e, BAFieldConstants.SQLSTATE, None) == BADatabaseConstants.SQLSTATE_UNIQUE: raise BABadRequestError(BAErrorsConstants.errors.notifiers.exists, name=name)
            raise readable(e)
    return get(nid)


def delete(nid):
    """The notifier row: its config rows and the users' entries on it cascade."""
    with tx() as c: need(c, BADatabaseConstants.TABLE_NOTIFIERS, nid); c.execute(BASqlConstants.DELETE_NOTIFIERS_BY_ID, (nid,))


def set_config(nid, config):
    """Upserts one notifier_config row per key: a new key appears, an existing one changes, an unmentioned one stays; created_at is kept."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_NOTIFIERS, nid)
        for k, v in config.items():
            c.execute(BASqlConstants.INSERT_NOTIFIER_CONFIG_UPSERT, (nid, k, v, now()))
    return get(nid)


def entries(user_id):
    """The user's own entries (every one of them, ordered by id)."""
    with tx() as c: return [UserNotifier.from_row(r) for r in c.execute(BASqlConstants.SELECT_USER_NOTIFIERS_BY_USER, (user_id,))]


def add_entry(user_id, notifier_id, address):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id); need(c, BADatabaseConstants.TABLE_NOTIFIERS, notifier_id)
        try: i = c.execute(BASqlConstants.INSERT_USER_NOTIFIERS, (user_id, notifier_id, address, now())).lastrowid
        except IntegrityError as e:
            if getattr(e, BAFieldConstants.SQLSTATE, None) == BADatabaseConstants.SQLSTATE_UNIQUE: raise BABadRequestError(BAErrorsConstants.errors.notifiers.entryExists, address=address)
            raise readable(e)
    return _entry(i)


def delete_entry(user_id, eid):
    """Delete ONE entry of ONE user: an entry id of another user is 'not found' and the row stays."""
    with tx() as c:
        if not c.execute(BASqlConstants.DELETE_USER_NOTIFIERS_BY_ID_AND_USER, (eid, user_id)).rowcount:
            raise BANotFoundError(BAErrorsConstants.errors.notifiers.entryNotFound, id=eid)


def for_user(user_id):
    """(notifier, address) pairs: one per entry of an ENABLED notifier, each with its config. Internal use only: the config
    carries the secret values (the dispatcher hands them to the service handler)."""
    out, by_key = [], {}
    with tx() as c:
        for r in c.execute(BASqlConstants.SELECT_NOTIFIERS_FOR_USER, (user_id,)):
            address = r[BAFieldConstants.ADDRESS]
            key = (r[BAFieldConstants.ID], address)
            n = by_key.get(key)
            if n is None:
                n = by_key[key] = Notifier.from_row(r, config={}, users_count=0)
                out.append((n, address))
            if r[BAFieldConstants.CONFIG_KEY] is not None:
                n.config[r[BAFieldConstants.CONFIG_KEY]] = r[BAFieldConstants.CONFIG_VALUE]
    return out
