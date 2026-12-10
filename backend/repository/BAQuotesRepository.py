"""Quotes, price history and the read queries that feed the collector, dashboard and charts. Returns plain dicts (read models, not table rows)."""

from ..database import IntegrityError, tx
from .BARepositoryUtil import need, now
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants
from ..common.constants.BAPatternConstants import BAPatternConstants

_MARKET_COLS = BASqlConstants.COLUMNS_PAIR_MARKETS_FEED
_MARKET_FROM = BASqlConstants.FROM_PAIR_MARKETS_JOIN


def watched_markets():
    """Every enabled market (on an enabled exchange) needed by an enabled opportunity, one entry per market."""
    with tx() as c:
        rows = c.execute(f"""{BASqlConstants.SELECT_FRAGMENT_4}{_MARKET_COLS}{BAPatternConstants.SPACE}{_MARKET_FROM}{BASqlConstants.WHERE_CROSS_OPPORTUNITY_EXCHANGES}""").fetchall()
    return [dict(r) for r in rows]


_LATEST = BASqlConstants.INSERT_LATEST_QUOTES_UPSERT
_HISTORY = BASqlConstants.INSERT_QUOTE_HISTORY_UPSERT


def save_many(items, ts):
    """Store `items` = [(market_id, {bid, ask, price, bid_depth?, ask_depth?}), ...] in ONE transaction (what one collector runner writes per cycle).
    A market deleted meanwhile breaks the transaction: then every item is stored on its own and the deleted ones are skipped. -> ids that could not be stored."""
    if not items: return []
    f = lambda q: (q.get(BAFieldConstants.BID), q.get(BAFieldConstants.ASK), q.get(BAFieldConstants.PRICE), q.get(BAFieldConstants.BID_DEPTH), q.get(BAFieldConstants.ASK_DEPTH))
    g = lambda q: (q.get(BAFieldConstants.ROUTE), q.get(BAFieldConstants.IMPACT_BPS))                          # what a DEX quote says about itself (latest only, not history)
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
    """One market with its pair, exchange and its latest quote (the same shape as watched_markets entries plus `bid, ask, price, bid_depth,
    ask_depth, route, impact_bps, fetched_at`), or None."""
    with tx() as c:
        r = c.execute(f"""{BASqlConstants.SELECT_FRAGMENT}{_MARKET_COLS}{BAPatternConstants.COMMA_SPACE}{BASqlConstants.COLUMNS_LATEST_QUOTE}{BAPatternConstants.SPACE}{_MARKET_FROM}{BASqlConstants.JOIN_LATEST_QUOTES}{BASqlConstants.WHERE_FRAGMENT_3}""", (mid,)).fetchone()
    return dict(r) if r else None


def save_quote(market_id, bid=None, ask=None, price=None, bid_depth=None, ask_depth=None, ts=None, route=None, impact_bps=None):
    """Overwrite the market's latest quote and append a history row stamped `ts` (the collector cycle time)."""
    ts = ts or now()
    with tx() as c:
        try:
            c.execute(_LATEST, (market_id, bid, ask, price, bid_depth, ask_depth, route, impact_bps, now()))
            c.execute(BASqlConstants.INSERT_QUOTE_HISTORY_UPSERT_BATCH, (market_id, ts, bid, ask, price, bid_depth, ask_depth))
        except IntegrityError: pass       # market was deleted while its quote was being fetched


def latest_quote(mid):
    """The latest stored quote of one market ({bid, ask, price, route, impact_bps, fetched_at}) or None."""
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_LATEST_QUOTES_FILTERED, (mid,)).fetchone()
        return dict(r) if r else None


def prune_history(days):
    with tx() as c: return c.execute(BASqlConstants.DELETE_QUOTE_HISTORY_FILTERED, (now() - int(days * 86400 * 1000),)).rowcount


def market_history_rows(mid, minutes):
    """ts/bid/ask/price rows of ONE market for the last `minutes` (only watched markets have history)."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_PAIR_MARKETS, mid)
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_QUOTE_HISTORY_FILTERED, (mid, now() - minutes * 60_000))]


def markets_with_quotes(pair_id):
    """Enabled markets of a pair on enabled exchanges, each with its latest quote (quote columns are None before the first fetch)."""
    with tx() as c:
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_PAIR_MARKETS_WITH_QUOTE, (pair_id,))]


def markets_for_quoting(pair_id):
    """The same markets, but with every column an ADAPTER reads (api_base, chain, both token addresses/decimals) plus the latest quote: this is
    the shape the scheduler hands to `fetch` (a target row of `pair_markets` alone has neither the venue address nor the tokens)."""
    with tx() as c:
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_PAIR_MARKETS_WITH_QUOTE_FULL, (pair_id,))]


def pair_markets(pair_id):
    """All markets of a pair (any enabled state) with exchange name, for chart legends."""
    with tx() as c:
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_PAIR_MARKETS_BASIC, (pair_id,))]


def history_rows(market_ids, minutes):
    """quote_history rows of several markets for the last `minutes`, oldest first."""
    if not market_ids: return []
    with tx() as c:
        q = f"{BASqlConstants.SELECT_QUOTE_HISTORY_2}{BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(market_ids))}{BASqlConstants.SQL_FRAGMENT_3}"
        return [dict(r) for r in c.execute(q, (now() - minutes * 60_000, *market_ids))]


def history_rows_between(market_ids, from_ts, to_ts):
    """quote_history rows of several markets between two unix-ms timestamps (inclusive), oldest first."""
    if not market_ids: return []
    with tx() as c:
        q = f"{BASqlConstants.SELECT_QUOTE_HISTORY_3}{BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(market_ids))}{BASqlConstants.SQL_FRAGMENT_3}"
        return [dict(r) for r in c.execute(q, (from_ts, to_ts, *market_ids))]


def history_bounds(market_ids):
    """(oldest ts, newest ts) stored for these markets, (None, None) when there is no history."""
    if not market_ids: return None, None
    with tx() as c:
        r = c.execute(f"{BASqlConstants.SELECT_QUOTE_HISTORY}{BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(market_ids))}{BAPatternConstants.CLOSE_PAREN}", tuple(market_ids)).fetchone()
        return r[BAFieldConstants.A], r[BAFieldConstants.B]
