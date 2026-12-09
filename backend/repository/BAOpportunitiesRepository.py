"""Read models for every opportunity type: the base row plus the markets it needs quoted."""
from ..database import tx
from .BAQuotesRepository import BAQuotesRepository
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.constants.BASqlConstants import BASqlConstants


def _base():
    return BASqlConstants.SELECT_OPPORTUNITIES_ALL


def _markets(r, links):
    """Cross: the pair's enabled markets on the selected enabled exchanges. Triangular: exactly its three markets."""
    if r[BAFieldConstants.TYPE] == BAVocabularyConstants.CROSS:
        if not r[BAFieldConstants.PAIR]: return []
        base, _, quote = r[BAFieldConstants.PAIR].partition(BAPatternConstants.SLASH)
        ms = [dict(m, base_symbol=base, quote_symbol=quote) for m in quotes.markets_with_quotes(r[BAFieldConstants.PAIR_ID])]
        return [m for m in ms if m[BAFieldConstants.EXCHANGE_ID] in links.get(r[BAFieldConstants.ID], [])]
    return [m for m in (quotes.get_market(i) for i in (r[BAFieldConstants.MARKET_1_ID], r[BAFieldConstants.MARKET_2_ID], r[BAFieldConstants.MARKET_3_ID])) if m]


def _links(c, oid=None):
    q = BASqlConstants.SELECT_CROSS_OPPORTUNITY_EXCHANGES + (BAPatternConstants.EMPTY if oid is None else BASqlConstants.WHERE_6)
    out = {}
    for r in c.execute(q + BASqlConstants.ORDER_3, () if oid is None else (oid,)): out.setdefault(r[BAFieldConstants.OPPORTUNITY_ID], []).append(r[BAFieldConstants.EXCHANGE_ID])
    return out


def _row(r, links):
    d = dict(r)
    if d[BAFieldConstants.TYPE] == BAVocabularyConstants.CROSS: d[BAFieldConstants.EXCHANGE_IDS] = links.get(d[BAFieldConstants.ID], [])
    else: d[BAFieldConstants.MARKET_IDS] = [d[BAFieldConstants.MARKET_1_ID], d[BAFieldConstants.MARKET_2_ID], d[BAFieldConstants.MARKET_3_ID]]
    d[BAFieldConstants.MARKETS] = _markets(d, links)
    return d


def list_all(user_id=None, type=None, enabled_only=False):
    with tx() as c:
        links = _links(c)
        rows = c.execute(_base() + BASqlConstants.WHERE_2
                         + (BAFieldConstants.AND_O_ENABLED_1 if enabled_only else BAPatternConstants.EMPTY) + BASqlConstants.ORDER_2,
                         (user_id, user_id, type, type)).fetchall()
        return [_row(r, links) for r in rows]


def get(oid):
    with tx() as c:
        r = c.execute(_base() + BASqlConstants.WHERE_5, (oid,)).fetchone()
        return _row(r, _links(c)) if r else None
