"""Builders that write straight through the repositories (no exchange calls), so tests can set up a world quickly."""
import time

from backend.repository import BAExchangesRepository as exchanges, BAPairsRepository as pairs, BAQuotesRepository as quotes, BAUsersRepository as users, BAWatchlistRepository as watchlist

ADMIN = 1


def exchange(name="bybit", kind="cex", base=None, chain=None):
    return exchanges.add(name, kind, base or f"https://api.{name}.test", chain or ("solana" if kind == "dex" else None))


def token(chain, address, symbol=None, decimals=9):
    """The token row for (chain, address), created when it does not exist yet."""
    from backend.repository import BATokensRepository as tokens
    return next((t for t in tokens.list_all() if (t.chain, t.address) == (chain, address)), None) or tokens.add(chain, address, symbol or address[:6], decimals)


def dex_market(ex, symbol, quote="USDC"):
    """Body fields of a dex market for the base token at address `symbol` against a quote token named `quote` (both created on the exchange's chain)."""
    return dict(base_token_id=token(ex.chain, symbol).id, quote_token_id=token(ex.chain, f"{quote}-mint", quote, 6).id)


def pair(base="BTC", quote="USDT", markets=()):
    """markets: [(exchange_id, market_type, symbol, fee_bps)]. For a dex market `symbol` is the BASE TOKEN ADDRESS: its tokens are created on the fly."""
    out = []
    for e, t, s, f in markets:
        if t == "dex": ex = exchanges.get(e); out.append(dict(exchange_id=e, market_type=t, market_symbol=None, fee_taker_bps=f, **dex_market(ex, s, quote)))
        else: out.append(dict(exchange_id=e, market_type=t, market_symbol=s, fee_taker_bps=f))
    return pairs.add(base, quote, out)


def world(fees=(10.0, 10.0)):
    """One BTC/USDT pair with a spot market on exchanges 'bybit' and 'binance'. Returns a dict of ids."""
    a, b = exchange("bybit"), exchange("binance")
    p = pair("BTC", "USDT", [(a.id, "spot", "BTCUSDT", fees[0]), (b.id, "spot", "BTCUSDT", fees[1])])
    return dict(ex_a=a.id, ex_b=b.id, pair=p.id, m_a=p.markets[0].id, m_b=p.markets[1].id)


def watch(pair_id, exchange_ids, user_id=ADMIN, min_gap=0.0):
    """The opportunity OBJECT (id, pair_id, exchange_ids, min_gap_bps) — the repository only hands out rows."""
    from backend.engine.opportunity.BAOpportunityLoader import get
    return get(watchlist.add(user_id, pair_id, sorted(exchange_ids), min_gap)["id"])


def history(market_id, rows):
    """rows: [(ts_ms, bid, ask)] written to quote_history (and nothing else)."""
    from backend.database import tx
    with tx() as c:
        for ts, bid, ask in rows:
            c.execute("INSERT INTO quote_history(pair_market_id, ts, bid, ask) VALUES(?,?,?,?)", (market_id, ts, bid, ask))


def history_many(rows):
    """rows: [(market_id, ts_ms, bid, ask)] in one transaction."""
    from backend.database import tx
    with tx() as c:
        for m, ts, bid, ask in rows:
            c.execute("INSERT INTO quote_history(pair_market_id, ts, bid, ask) VALUES(?,?,?,?)", (m, ts, bid, ask))


def now_ms(): return int(time.time() * 1000)
