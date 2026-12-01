"""Builders that write straight through the repositories (no exchange calls), so tests can set up a world quickly."""
import time

from backend.repository import exchanges, pairs, quotes, users, watchlist

ADMIN = 1


def exchange(name="bybit", kind="cex", base=None):
    return exchanges.add(name, kind, base or f"https://api.{name}.test")


def pair(base="BTC", quote="USDT", markets=()):
    """markets: [(exchange_id, market_type, symbol, fee_bps)]"""
    return pairs.add(base, quote, [dict(exchange_id=e, market_type=t, market_symbol=s, fee_taker_bps=f) for e, t, s, f in markets])


def world(fees=(10.0, 10.0)):
    """One BTC/USDT pair with a spot market on exchanges 'bybit' and 'binance'. Returns a dict of ids."""
    a, b = exchange("bybit"), exchange("binance")
    p = pair("BTC", "USDT", [(a.id, "spot", "BTCUSDT", fees[0]), (b.id, "spot", "BTCUSDT", fees[1])])
    return dict(ex_a=a.id, ex_b=b.id, pair=p.id, m_a=p.markets[0].id, m_b=p.markets[1].id)


def watch(pair_id, exchange_ids, user_id=ADMIN, min_gap=0.0):
    return watchlist.add(user_id, pair_id, sorted(exchange_ids), min_gap)


def history(market_id, rows):
    """rows: [(ts_ms, bid, ask)] written to quote_history (and nothing else)."""
    from backend.db import tx
    with tx() as c:
        for ts, bid, ask in rows:
            c.execute("INSERT INTO quote_history(pair_market_id, ts, bid, ask) VALUES(?,?,?,?)", (market_id, ts, bid, ask))


def history_many(rows):
    """rows: [(market_id, ts_ms, bid, ask)] in one transaction."""
    from backend.db import tx
    with tx() as c:
        for m, ts, bid, ask in rows:
            c.execute("INSERT INTO quote_history(pair_market_id, ts, bid, ask) VALUES(?,?,?,?)", (m, ts, bid, ask))


def now_ms(): return int(time.time() * 1000)
