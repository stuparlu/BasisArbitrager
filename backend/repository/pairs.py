from ..db import IntegrityError, tx
from ..entity import Pair, PairMarket
from ._util import need, now, readable


def _markets(c, pair_id):
    q = """SELECT m.id, m.pair_id, m.exchange_id, e.name AS exchange, e.kind, e.api_base, m.market_type, m.market_symbol, m.fee_taker_bps, m.enabled,
                  m.base_token_id, m.quote_token_id, COALESCE(m.market_symbol, bt.symbol || '/' || qt.symbol) AS symbol_label
           FROM pair_markets m JOIN exchanges e ON e.id=m.exchange_id
           LEFT JOIN tokens bt ON bt.id=m.base_token_id LEFT JOIN tokens qt ON qt.id=m.quote_token_id WHERE m.pair_id=? ORDER BY m.id"""
    return [PairMarket.from_row(r) for r in c.execute(q, (pair_id,))]


def _pair(c, p):
    return Pair.from_row(p, name=f"{p['base_symbol']}/{p['quote_symbol']}", supported_exchanges=[r[0] for r in c.execute("SELECT exchange_id FROM exchange_pair_mapping WHERE pair_id=? ORDER BY exchange_id", (p["id"],))], markets=_markets(c, p["id"]),
                         watchers=c.execute("SELECT COUNT(*) FROM watchlist WHERE pair_id=?", (p["id"],)).fetchone()[0])


def list_all():
    with tx() as c: return [_pair(c, p) for p in c.execute("SELECT * FROM pairs ORDER BY id")]


def get(pid):
    with tx() as c:
        p = c.execute("SELECT * FROM pairs WHERE id=?", (pid,)).fetchone()
        return _pair(c, p) if p else None


def _insert_market(c, pid, m):
    need(c, "exchanges", m["exchange_id"], "exchange")
    return c.execute("INSERT INTO pair_markets(pair_id, exchange_id, market_type, market_symbol, base_token_id, quote_token_id, fee_taker_bps, created_at) VALUES(?,?,?,?,?,?,?,?)",
                     (pid, m["exchange_id"], m["market_type"], m.get("market_symbol"), m.get("base_token_id"), m.get("quote_token_id"), m["fee_taker_bps"], now())).lastrowid


def add(base, quote, markets=()):
    """markets: [{exchange_id, market_type, market_symbol | base_token_id + quote_token_id, fee_taker_bps}] fully validated by the service. All-or-nothing."""
    with tx() as c:
        try:
            pid = c.execute("INSERT INTO pairs(base_symbol, quote_symbol, created_at) VALUES(?,?,?)", (base, quote, now())).lastrowid
            for m in markets: _insert_market(c, pid, m)
        except IntegrityError as e: raise readable(e)
    return get(pid)


def delete(pid):
    with tx() as c: need(c, "pairs", pid, "pair"); c.execute("DELETE FROM pairs WHERE id=?", (pid,))


def add_market(pid, m):
    with tx() as c:
        need(c, "pairs", pid, "pair")
        try: _insert_market(c, pid, m)
        except IntegrityError as e: raise readable(e)
    return get(pid)


def update_market(mid, fee_taker_bps=None, enabled=None, market_symbol=None):
    with tx() as c:
        m = need(c, "pair_markets", mid, "market")
        try:
            if fee_taker_bps is not None: c.execute("UPDATE pair_markets SET fee_taker_bps=? WHERE id=?", (fee_taker_bps, mid))
            if enabled is not None: c.execute("UPDATE pair_markets SET enabled=? WHERE id=?", (int(bool(enabled)), mid))
            if market_symbol is not None: c.execute("UPDATE pair_markets SET market_symbol=? WHERE id=?", (market_symbol, mid))
        except IntegrityError as e: raise readable(e)
    return get(m["pair_id"])


def delete_market(mid):
    with tx() as c:
        m = need(c, "pair_markets", mid, "market"); c.execute("DELETE FROM pair_markets WHERE id=?", (mid,))
    return get(m["pair_id"])
