from ..database import IntegrityError, tx
from ..entity import Account
from .BARepositoryUtil import need, now
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.ACCOUNTS_SELECT_WITH_USER


def _with_keys(c, rows):
    keys = {}
    for r in c.execute(BASqlConstants.SELECT_EXCHANGE_CREDENTIALS_ORDERED): keys.setdefault(r[BAFieldConstants.ACCOUNT_ID], []).append(r[BAFieldConstants.CREDENTIAL_KEY])
    return [Account.from_row(r, credential_keys=keys.get(r[BAFieldConstants.ID], [])) for r in rows]


def list_all(user_id=None):
    """Accounts with the NAMES of their stored credential keys (never the values)."""
    with tx() as c:
        return _with_keys(c, c.execute(_SQL + BASqlConstants.WHERE_ORDERED, (user_id, user_id)).fetchall())


def get(aid):
    with tx() as c:
        rows = _with_keys(c, c.execute(_SQL + BASqlConstants.WHERE_3, (aid,)).fetchall())
        return rows[0] if rows else None


def add(user_id, exchange_id, label, is_demo=False):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id); need(c, BADatabaseConstants.TABLE_EXCHANGES, exchange_id)
        try: i = c.execute(BASqlConstants.INSERT_ACCOUNTS, (user_id, exchange_id, label, int(bool(is_demo)), now())).lastrowid
        except IntegrityError: raise BABadRequestError(BAErrorsConstants.errors.accounts.exists)
    return get(i)


def update(aid, label=None, is_demo=None, enabled=None):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_ACCOUNTS, aid)
        try:
            if label is not None: c.execute(BASqlConstants.UPDATE_ACCOUNTS_BY_ID_3, (label, aid))
            if is_demo is not None: c.execute(BASqlConstants.UPDATE_ACCOUNTS_BY_ID_2, (int(bool(is_demo)), aid))
            if enabled is not None: c.execute(BASqlConstants.UPDATE_ACCOUNTS_BY_ID, (int(bool(enabled)), aid))
        except IntegrityError: raise BABadRequestError(BAErrorsConstants.errors.accounts.duplicateLabel)
    return get(aid)


def delete(aid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_ACCOUNTS, aid); c.execute(BASqlConstants.DELETE_ACCOUNTS_BY_ID, (aid,))


def set_credentials(account_id, creds):
    """creds: {credential_key: value}, already validated. Upserts one row per key; keys not mentioned are kept."""
    with tx() as c:
        a = need(c, BADatabaseConstants.TABLE_ACCOUNTS, account_id)
        for k, v in creds.items():
            c.execute(BASqlConstants.INSERT_CREDENTIALS_UPSERT, (account_id, a[BAFieldConstants.EXCHANGE_ID], k, v, now()))
    return get(account_id)


def delete_credential(account_id, key):
    with tx() as c:
        if not c.execute(BASqlConstants.DELETE_EXCHANGE_CREDENTIALS_BY_ACCOUNT, (account_id, key)).rowcount: raise BANotFoundError(BAErrorsConstants.errors.accounts.noCredential, id=account_id, key=key)
    return get(account_id)


def get_credentials(account_id=None, exchange=None, user_id=None):
    """(account info + {key: value}) for an account id, or the first enabled account on `exchange` (optionally of one user). Internal use only:
    the only place secret values leave the database."""
    if not account_id and not exchange: return None
    with tx() as c:
        q = BASqlConstants.SELECT_ACCOUNTS_FILTERED
        a = (c.execute(q + BAFieldConstants.A_ID, (account_id,)) if account_id else c.execute(q + BASqlConstants.CLAUSE_ACCOUNT_BY_EXCHANGE_AND_USER, (exchange, user_id, user_id))).fetchone()
        if not a: return None
        vals = {r[BAFieldConstants.CREDENTIAL_KEY]: r[BAFieldConstants.CREDENTIAL_VALUE] for r in c.execute(BASqlConstants.SELECT_EXCHANGE_CREDENTIALS_BY_ACCOUNT, (a[BAFieldConstants.ID],))}
    return dict(a) | {BAFieldConstants.IS_DEMO: bool(a[BAFieldConstants.IS_DEMO]), BAFieldConstants.CREDENTIALS: vals}
