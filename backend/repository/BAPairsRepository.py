from ..database import IntegrityError, tx
from ..entity import Pair, PairMarket
from .BARepositoryUtil import need, now, readable
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants
from ..common.constants.BAPatternConstants import BAPatternConstants


def _markets(c, pair_id):
    q = BASqlConstants.SELECT_PAIR_MARKETS_WITH_TOKENS
    return [PairMarket.from_row(r) for r in c.execute(q, (pair_id,))]


def _pair(c, p):
    return Pair.from_row(p, name=f"{p[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{p[BAFieldConstants.QUOTE_SYMBOL]}", supported_exchanges=[r[0] for r in c.execute(BASqlConstants.SELECT_EXCHANGE_PAIR_MAPPING_BY_PAIR_2, (p[BAFieldConstants.ID],))], markets=_markets(c, p[BAFieldConstants.ID]),
                         watchers=c.execute(BASqlConstants.SELECT_CROSS_OPPORTUNITIES_BY_PAIR_COUNT, (p[BAFieldConstants.ID],)).fetchone()[0])


def list_all():
    with tx() as c: return [_pair(c, p) for p in c.execute(BASqlConstants.SELECT_PAIRS_ORDERED)]


def get(pid):
    with tx() as c:
        p = c.execute(BASqlConstants.SELECT_PAIRS_BY_ID, (pid,)).fetchone()
        return _pair(c, p) if p else None


def _insert_market(c, pid, m):
    need(c, BADatabaseConstants.TABLE_EXCHANGES, m[BAFieldConstants.EXCHANGE_ID])
    return c.execute(BASqlConstants.INSERT_PAIR_MARKETS,
                     (pid, m[BAFieldConstants.EXCHANGE_ID], m[BAFieldConstants.MARKET_TYPE], m.get(BAFieldConstants.MARKET_SYMBOL), m.get(BAFieldConstants.BASE_TOKEN_ID), m.get(BAFieldConstants.QUOTE_TOKEN_ID), m[BAFieldConstants.FEE_TAKER_BPS], now())).lastrowid


def add(base, quote, markets=()):
    """markets: [{exchange_id, market_type, market_symbol | base_token_id + quote_token_id, fee_taker_bps}] fully validated by the service. All-or-nothing."""
    with tx() as c:
        try:
            pid = c.execute(BASqlConstants.INSERT_PAIRS, (base, quote, now())).lastrowid
            for m in markets: _insert_market(c, pid, m)
        except IntegrityError as e: raise readable(e)
    return get(pid)


def delete(pid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_PAIRS, pid); c.execute(BASqlConstants.DELETE_PAIRS_BY_ID, (pid,))


def add_market(pid, m):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_PAIRS, pid)
        try: _insert_market(c, pid, m)
        except IntegrityError as e: raise readable(e)
    return get(pid)


def update_market(mid, fee_taker_bps=None, enabled=None, market_symbol=None):
    with tx() as c:
        m = need(c, BADatabaseConstants.TABLE_PAIR_MARKETS, mid)
        try:
            if fee_taker_bps is not None: c.execute(BASqlConstants.UPDATE_PAIR_MARKETS_BY_ID_2, (fee_taker_bps, mid))
            if enabled is not None: c.execute(BASqlConstants.UPDATE_PAIR_MARKETS_BY_ID, (int(bool(enabled)), mid))
            if market_symbol is not None: c.execute(BASqlConstants.UPDATE_PAIR_MARKETS_BY_ID_3, (market_symbol, mid))
        except IntegrityError as e: raise readable(e)
    return get(m[BAFieldConstants.PAIR_ID])


def delete_market(mid):
    with tx() as c:
        m = need(c, BADatabaseConstants.TABLE_PAIR_MARKETS, mid); c.execute(BASqlConstants.DELETE_PAIR_MARKETS_BY_ID, (mid,))
    return get(m[BAFieldConstants.PAIR_ID])
