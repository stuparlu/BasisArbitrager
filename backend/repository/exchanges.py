from ..db import IntegrityError, tx
from ..entity import Exchange
from ._util import need, now

_SQL = """SELECT e.*, (SELECT COUNT(*) FROM accounts a WHERE a.exchange_id=e.id) AS accounts_count,
                      (SELECT COUNT(*) FROM pair_markets m WHERE m.exchange_id=e.id) AS markets_count FROM exchanges e"""


def list_all():
    with tx() as c: return [Exchange.from_row(r) for r in c.execute(_SQL + " ORDER BY e.id")]


def get(eid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE e.id=?", (eid,)).fetchone()
        return Exchange.from_row(r) if r else None


def add(name, kind, api_base):
    with tx() as c:
        try: i = c.execute("INSERT INTO exchanges(name, kind, api_base, created_at) VALUES(?,?,?,?)", (name, kind, api_base, now())).lastrowid
        except IntegrityError: raise ValueError(f"exchange '{name}' already exists")
    return get(i)


def update(eid, enabled=None, api_base=None, kind=None, stream_enabled=None):
    with tx() as c:
        need(c, "exchanges", eid, "exchange")
        if enabled is not None: c.execute("UPDATE exchanges SET enabled=? WHERE id=?", (int(bool(enabled)), eid))
        if api_base is not None: c.execute("UPDATE exchanges SET api_base=? WHERE id=?", (api_base, eid))
        if kind is not None: c.execute("UPDATE exchanges SET kind=? WHERE id=?", (kind, eid))
        if stream_enabled is not None: c.execute("UPDATE exchanges SET stream_enabled=? WHERE id=?", (int(bool(stream_enabled)), eid))
    return get(eid)


def delete(eid):
    with tx() as c: need(c, "exchanges", eid, "exchange"); c.execute("DELETE FROM exchanges WHERE id=?", (eid,))
