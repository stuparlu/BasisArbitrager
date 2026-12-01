from ..db import IntegrityError, tx
from ..entity import Account
from ._util import need, now

_SQL = """SELECT a.id, a.user_id, a.exchange_id, a.label, a.is_demo, a.enabled, u.username AS user, e.name AS exchange
          FROM accounts a JOIN users u ON u.id=a.user_id JOIN exchanges e ON e.id=a.exchange_id"""


def _with_keys(c, rows):
    keys = {}
    for r in c.execute("SELECT account_id, credential_key FROM exchange_credentials ORDER BY id"): keys.setdefault(r["account_id"], []).append(r["credential_key"])
    return [Account.from_row(r, credential_keys=keys.get(r["id"], [])) for r in rows]


def list_all(user_id=None):
    """Accounts with the NAMES of their stored credential keys (never the values)."""
    with tx() as c:
        return _with_keys(c, c.execute(_SQL + " WHERE (? IS NULL OR a.user_id=?) ORDER BY a.id", (user_id, user_id)).fetchall())


def get(aid):
    with tx() as c:
        rows = _with_keys(c, c.execute(_SQL + " WHERE a.id=?", (aid,)).fetchall())
        return rows[0] if rows else None


def add(user_id, exchange_id, label, is_demo=False):
    with tx() as c:
        need(c, "users", user_id, "user"); need(c, "exchanges", exchange_id, "exchange")
        try: i = c.execute("INSERT INTO accounts(user_id, exchange_id, label, is_demo, created_at) VALUES(?,?,?,?,?)", (user_id, exchange_id, label, int(bool(is_demo)), now())).lastrowid
        except IntegrityError: raise ValueError("this user already has an account with that label on that exchange")
    return get(i)


def update(aid, label=None, is_demo=None, enabled=None):
    with tx() as c:
        need(c, "accounts", aid, "account")
        try:
            if label is not None: c.execute("UPDATE accounts SET label=? WHERE id=?", (label, aid))
            if is_demo is not None: c.execute("UPDATE accounts SET is_demo=? WHERE id=?", (int(bool(is_demo)), aid))
            if enabled is not None: c.execute("UPDATE accounts SET enabled=? WHERE id=?", (int(bool(enabled)), aid))
        except IntegrityError: raise ValueError("duplicate account label")
    return get(aid)


def delete(aid):
    with tx() as c: need(c, "accounts", aid, "account"); c.execute("DELETE FROM accounts WHERE id=?", (aid,))


def set_credentials(account_id, creds):
    """creds: {credential_key: value}, already validated. Upserts one row per key; keys not mentioned are kept."""
    with tx() as c:
        a = need(c, "accounts", account_id, "account")
        for k, v in creds.items():
            c.execute("""INSERT INTO exchange_credentials(account_id, exchange_id, credential_key, credential_value, created_at) VALUES(?,?,?,?,?)
                         ON CONFLICT(account_id, credential_key) DO UPDATE SET credential_value=excluded.credential_value""", (account_id, a["exchange_id"], k, v, now()))
    return get(account_id)


def delete_credential(account_id, key):
    with tx() as c:
        if not c.execute("DELETE FROM exchange_credentials WHERE account_id=? AND credential_key=?", (account_id, key)).rowcount: raise LookupError(f"account {account_id} has no credential '{key}'")
    return get(account_id)


def get_credentials(account_id=None, exchange=None, user_id=None):
    """(account info + {key: value}) for an account id, or the first enabled account on `exchange` (optionally of one user). Internal use only:
    the only place secret values leave the database."""
    if not account_id and not exchange: return None
    with tx() as c:
        q = "SELECT a.id, a.label, a.is_demo, a.user_id, e.name AS exchange, e.api_base FROM accounts a JOIN exchanges e ON e.id=a.exchange_id WHERE a.enabled=1 AND "
        a = (c.execute(q + "a.id=?", (account_id,)) if account_id else c.execute(q + "e.name=? AND (? IS NULL OR a.user_id=?) ORDER BY a.id", (exchange, user_id, user_id))).fetchone()
        if not a: return None
        vals = {r["credential_key"]: r["credential_value"] for r in c.execute("SELECT credential_key, credential_value FROM exchange_credentials WHERE account_id=?", (a["id"],))}
    return dict(a) | {"is_demo": bool(a["is_demo"]), "credentials": vals}
