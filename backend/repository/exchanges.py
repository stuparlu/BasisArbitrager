from ..db import IntegrityError, tx
from ..entity import Exchange
from ._util import need, now, readable
from ..strings import T
from ..util.errors import BadRequest

_SQL = """SELECT e.*, (SELECT COUNT(*) FROM accounts a WHERE a.exchange_id=e.id) AS accounts_count,
                      (SELECT COUNT(*) FROM pair_markets m WHERE m.exchange_id=e.id) AS markets_count FROM exchanges e"""


def list_all():
    with tx() as c: return [Exchange.from_row(r) for r in c.execute(_SQL + " ORDER BY e.id")]


def get(eid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE e.id=?", (eid,)).fetchone()
        return Exchange.from_row(r) if r else None


def add(name, kind, api_base, chain=None):
    with tx() as c:
        try: i = c.execute("INSERT INTO exchanges(name, kind, api_base, chain, created_at) VALUES(?,?,?,?,?)", (name, kind, api_base, chain, now())).lastrowid
        except IntegrityError as e:
            if getattr(e, "sqlstate", None) == "23505": raise BadRequest(T.errors.exchanges.exists, name=name)
            raise readable(e)
    return get(i)


def update(eid, enabled=None, api_base=None, kind=None, stream_enabled=None, chain=None):
    """`kind` and `chain` go together (the schema wants a chain exactly for a dex): pass chain=None with kind='cex' to clear it."""
    with tx() as c:
        need(c, "exchanges", eid)
        if kind is not None or chain is not None:
            try: c.execute("UPDATE exchanges SET kind=COALESCE(?::exchange_kind, kind), chain=? WHERE id=?", (kind, chain, eid))
            except IntegrityError as e: raise readable(e)
        if enabled is not None: c.execute("UPDATE exchanges SET enabled=? WHERE id=?", (int(bool(enabled)), eid))
        if api_base is not None: c.execute("UPDATE exchanges SET api_base=? WHERE id=?", (api_base, eid))
        if stream_enabled is not None: c.execute("UPDATE exchanges SET stream_enabled=? WHERE id=?", (int(bool(stream_enabled)), eid))
    return get(eid)


def delete(eid):
    with tx() as c: need(c, "exchanges", eid); c.execute("DELETE FROM exchanges WHERE id=?", (eid,))
