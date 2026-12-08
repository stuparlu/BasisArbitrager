"""Quotes, price history and the read queries that feed the collector, dashboard and charts. Returns plain dicts (read models, not table rows)."""

from ..db import IntegrityError, tx
from ._util import need, now

_MARKET_COLS = """m.id, m.pair_id, m.exchange_id, e.name AS exchange, e.api_base, m.market_type, m.market_symbol, m.fee_taker_bps, e.chain, p.base_symbol, p.quote_symbol,
                  bt.address AS base_address, bt.decimals AS base_decimals, bt.symbol AS base_token_symbol,
                  qt.address AS quote_address, qt.decimals AS quote_decimals, qt.symbol AS quote_token_symbol"""
_MARKET_FROM = """FROM pair_markets m JOIN pairs p ON p.id=m.pair_id JOIN exchanges e ON e.id=m.exchange_id
                  LEFT JOIN tokens bt ON bt.id=m.base_token_id LEFT JOIN tokens qt ON qt.id=m.quote_token_id"""


def watched_markets():
    """Every enabled market (on an enabled exchange) needed by an enabled opportunity, one entry per market."""
    with tx() as c:
        rows = c.execute(f"""SELECT DISTINCT {_MARKET_COLS} {_MARKET_FROM}
                             WHERE m.enabled=1 AND e.enabled=1 AND (
                               EXISTS (SELECT 1 FROM cross_opportunity_exchanges ce JOIN opportunities o ON o.id=ce.opportunity_id
                                        JOIN cross_opportunities co ON co.opportunity_id=o.id
                                        WHERE o.enabled=1 AND ce.exchange_id=m.exchange_id AND co.pair_id=m.pair_id)
                               OR EXISTS (SELECT 1 FROM triangular_opportunities t JOIN opportunities o2 ON o2.id=t.opportunity_id
                                           WHERE o2.enabled=1 AND m.id IN (t.market_1_id, t.market_2_id, t.market_3_id)))
                             ORDER BY m.id""").fetchall()
    return [dict(r) for r in rows]


_LATEST = """INSERT INTO latest_quotes(pair_market_id, bid, ask, price, bid_depth, ask_depth, route, impact_bps, fetched_at) VALUES(?,?,?,?,?,?,?,?,?)
             ON CONFLICT(pair_market_id) DO UPDATE SET bid=excluded.bid, ask=excluded.ask, price=excluded.price,
             bid_depth=excluded.bid_depth, ask_depth=excluded.ask_depth, route=excluded.route, impact_bps=excluded.impact_bps, fetched_at=excluded.fetched_at"""
_HISTORY = """INSERT INTO quote_history(pair_market_id, ts, bid, ask, price, bid_depth, ask_depth) VALUES(?,?,?,?,?,?,?)
              ON CONFLICT(pair_market_id, ts) DO UPDATE SET bid=excluded.bid, ask=excluded.ask, price=excluded.price,
              bid_depth=excluded.bid_depth, ask_depth=excluded.ask_depth"""


def save_many(items, ts):
    """Store `items` = [(market_id, {bid, ask, price, bid_depth?, ask_depth?}), ...] in ONE transaction (what one collector runner writes per cycle).
    A market deleted meanwhile breaks the transaction: then every item is stored on its own and the deleted ones are skipped. -> ids that could not be stored."""
    if not items: return []
    f = lambda q: (q.get("bid"), q.get("ask"), q.get("price"), q.get("bid_depth"), q.get("ask_depth"))
    g = lambda q: (q.get("route"), q.get("impact_bps"))                          # what a DEX quote says about itself (latest only, not history)
    try:
        with tx() as c:
            t = now()
            for mid, q in items:
                c.execute(_LATEST, (mid, *f(q), *g(q), t)); c.execute(_HISTORY, (mid, ts, *f(q)))
        return []
    except IntegrityError:
        lost = []
        for mid, q in items:
            try:
                with tx() as c: c.execute(_LATEST, (mid, *f(q), *g(q), now())); c.execute(_HISTORY, (mid, ts, *f(q)))
            except IntegrityError: lost.append(mid)
        return lost


def get_market(mid):
    """One market with its pair and exchange info (same shape as watched_markets entries), or None."""
    with tx() as c:
        r = c.execute(f"""SELECT {_MARKET_COLS} {_MARKET_FROM} WHERE m.id=?""", (mid,)).fetchone()
    return dict(r) if r else None


def save_quote(market_id, bid=None, ask=None, price=None, bid_depth=None, ask_depth=None, ts=None, route=None, impact_bps=None):
    """Overwrite the market's latest quote and append a history row stamped `ts` (the collector cycle time)."""
    ts = ts or now()
    with tx() as c:
        try:
            c.execute(_LATEST, (market_id, bid, ask, price, bid_depth, ask_depth, route, impact_bps, now()))
            c.execute("""INSERT INTO quote_history(pair_market_id, ts, bid, ask, price, bid_depth, ask_depth) VALUES(?,?,?,?,?,?,?)
                         ON CONFLICT(pair_market_id, ts) DO UPDATE SET bid=excluded.bid, ask=excluded.ask, price=excluded.price,
                         bid_depth=excluded.bid_depth, ask_depth=excluded.ask_depth""", (market_id, ts, bid, ask, price, bid_depth, ask_depth))
        except IntegrityError: pass       # market was deleted while its quote was being fetched


def latest_quote(mid):
    """The latest stored quote of one market ({bid, ask, price, route, impact_bps, fetched_at}) or None."""
    with tx() as c:
        r = c.execute("SELECT bid, ask, price, route, impact_bps, fetched_at FROM latest_quotes WHERE pair_market_id=?", (mid,)).fetchone()
        return dict(r) if r else None


def prune_history(days):
    with tx() as c: return c.execute("DELETE FROM quote_history WHERE ts < ?", (now() - int(days * 86400 * 1000),)).rowcount


def market_history_rows(mid, minutes):
    """ts/bid/ask/price rows of ONE market for the last `minutes` (only watched markets have history)."""
    with tx() as c:
        need(c, "pair_markets", mid)
        return [dict(r) for r in c.execute("SELECT ts, bid, ask, price FROM quote_history WHERE pair_market_id=? AND ts>=? ORDER BY ts", (mid, now() - minutes * 60_000))]


def markets_with_quotes(pair_id):
    """Enabled markets of a pair on enabled exchanges, each with its latest quote (quote columns are None before the first fetch)."""
    with tx() as c:
        return [dict(r) for r in c.execute("""SELECT m.*, e.name AS exchange, q.bid, q.ask, q.price, q.bid_depth, q.ask_depth, q.route, q.impact_bps, q.fetched_at FROM pair_markets m
                                              JOIN exchanges e ON e.id=m.exchange_id LEFT JOIN latest_quotes q ON q.pair_market_id=m.id
                                              WHERE m.pair_id=? AND m.enabled=1 AND e.enabled=1 ORDER BY m.id""", (pair_id,))]


def pair_markets(pair_id):
    """All markets of a pair (any enabled state) with exchange name, for chart legends."""
    with tx() as c:
        return [dict(r) for r in c.execute("""SELECT m.id, m.fee_taker_bps, m.enabled, e.name AS exchange, m.market_type, m.exchange_id
                                              FROM pair_markets m JOIN exchanges e ON e.id=m.exchange_id WHERE m.pair_id=? ORDER BY m.id""", (pair_id,))]


def history_rows(market_ids, minutes):
    """quote_history rows of several markets for the last `minutes`, oldest first."""
    if not market_ids: return []
    with tx() as c:
        q = f"SELECT pair_market_id, ts, bid, ask, price FROM quote_history WHERE ts >= ? AND pair_market_id IN ({','.join('?' * len(market_ids))}) ORDER BY ts"
        return [dict(r) for r in c.execute(q, (now() - minutes * 60_000, *market_ids))]


def history_rows_between(market_ids, from_ts, to_ts):
    """quote_history rows of several markets between two unix-ms timestamps (inclusive), oldest first."""
    if not market_ids: return []
    with tx() as c:
        q = f"SELECT pair_market_id, ts, bid, ask, price FROM quote_history WHERE ts >= ? AND ts <= ? AND pair_market_id IN ({','.join('?' * len(market_ids))}) ORDER BY ts"
        return [dict(r) for r in c.execute(q, (from_ts, to_ts, *market_ids))]


def history_bounds(market_ids):
    """(oldest ts, newest ts) stored for these markets, (None, None) when there is no history."""
    if not market_ids: return None, None
    with tx() as c:
        r = c.execute(f"SELECT MIN(ts) AS a, MAX(ts) AS b FROM quote_history WHERE pair_market_id IN ({','.join('?' * len(market_ids))})", tuple(market_ids)).fetchone()
        return r["a"], r["b"]
