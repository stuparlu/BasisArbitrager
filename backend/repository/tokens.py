from ..db import IntegrityError, tx
from ..entity import Token
from ._util import need, now, readable
from ..strings import T
from ..util.errors import BadRequest

_SQL = """SELECT t.*, (SELECT COUNT(*) FROM pair_markets m WHERE m.base_token_id=t.id OR m.quote_token_id=t.id) AS markets_count FROM tokens t"""


def list_all():
    with tx() as c: return [Token.from_row(r) for r in c.execute(_SQL + " ORDER BY t.chain, t.symbol, t.id")]


def get(tid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE t.id=?", (tid,)).fetchone()
        return Token.from_row(r) if r else None


def add(chain, address, symbol, decimals):
    with tx() as c:
        try: i = c.execute("INSERT INTO tokens(chain, address, symbol, decimals, created_at) VALUES(?,?,?,?,?)", (chain, address, symbol, int(decimals), now())).lastrowid
        except IntegrityError as e:
            if getattr(e, "sqlstate", None) == "23505": raise BadRequest(T.errors.tokens.exists, chain=chain)
            raise readable(e)
    return get(i)


def set_enabled(tid, enabled):
    with tx() as c:
        need(c, "tokens", tid); c.execute("UPDATE tokens SET enabled=? WHERE id=?", (int(bool(enabled)), tid))
    return get(tid)


def delete(tid):
    """Deletes the token AND every market that trades it (ON DELETE CASCADE; the UI confirm says how many)."""
    with tx() as c: need(c, "tokens", tid); c.execute("DELETE FROM tokens WHERE id=?", (tid,))
