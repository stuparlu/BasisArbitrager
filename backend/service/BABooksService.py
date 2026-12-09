"""Live view of one market, read from the engine's memory store (never fetched here): the depth the collector fetched for it, or — for a
DEX, which has no order book — the latest quote the collector stored. Asking for a book registers the demand (`memory.want_book`), so the
next monitoring cycle fetches it under the exchange's request budget (docs/memory-plan.md 3.2); until then the answer says `pending`."""
import time

from ..engine import exchange as adapters
from ..engine import memory
from ..repository import BAQuotesRepository as quotes
from ..repository import BASettingsRepository as settings
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.literals.BAEngineLiterals import BAEngineLiterals


def _summary(b):
    if b[BAFieldConstants.KIND] == BAFieldConstants.ORDERBOOK: bid, ask = (b[BAFieldConstants.BIDS][0][0] if b[BAFieldConstants.BIDS] else None), (b[BAFieldConstants.ASKS][0][0] if b[BAFieldConstants.ASKS] else None)
    else: bid, ask = b[BAFieldConstants.BID], b[BAFieldConstants.ASK]
    mid = (bid + ask) / 2 if bid and ask else (bid or ask)
    return dict(bid=bid, ask=ask, mid=mid, spread_bps=round((ask - bid) / mid * 1e4, 2) if bid and ask else None)


def _labelled(m, b):
    """The market block every answer carries, so the page can title the table."""
    return dict(b, **{BAFieldConstants.MARKET: {BAFieldConstants.ID: m[BAFieldConstants.ID], BAFieldConstants.PAIR: f"{m[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{m[BAFieldConstants.QUOTE_SYMBOL]}", BAFieldConstants.EXCHANGE: m[BAFieldConstants.EXCHANGE], BAFieldConstants.MARKET_TYPE: m[BAFieldConstants.MARKET_TYPE], BAFieldConstants.MARKET_SYMBOL: m[BAFieldConstants.MARKET_SYMBOL]}})


def _stored_quote(m, now_ms):
    """A DEX market: its latest stored quote (what the collector got from the venue); no request is made."""
    q = quotes.latest_quote(m[BAFieldConstants.ID])
    if not q or not (q[BAFieldConstants.BID] and q[BAFieldConstants.ASK]): raise BABadRequestError(BAErrorsConstants.errors.books.noQuote)
    a = adapters.get(m[BAFieldConstants.EXCHANGE])
    b = dict(kind=BAFieldConstants.QUOTE, bid=q[BAFieldConstants.BID], ask=q[BAFieldConstants.ASK], fetched_at=q[BAFieldConstants.FETCHED_AT], ts=q[BAFieldConstants.FETCHED_AT], route=q[BAFieldConstants.ROUTE], impact_bps=q[BAFieldConstants.IMPACT_BPS], quote_usd=a.setting(BASettingKeyConstants.DEX_QUOTE_USD) if hasattr(a, BAFieldConstants.SETTING) else None, cached=False)
    return dict(b, summary=_summary(b), **{BAFieldConstants.AGE_S: round((now_ms - q[BAFieldConstants.FETCHED_AT]) / 1000, 1) if q[BAFieldConstants.FETCHED_AT] else None})


def market_book(mid, depth=20):
    m = quotes.get_market(mid)
    if not m: raise BANotFoundError(BAErrorsConstants.errors.books.marketNotFound, mid=mid)
    interval_ms = settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S) * 1000
    now = int(time.time() * 1000)
    if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.DEX: return _labelled(m, _stored_quote(m, now))
    depth = max(1, min(int(depth), settings.value(BASettingKeyConstants.BOOK_MAX_DEPTH)))
    memory.want_book(mid, depth, now + int(interval_ms * BAEngineLiterals.BOOK_DEMAND_IDLE_CYCLES))          # the next cycle fetches it
    b = memory.book(mid, depth)
    if not b: return _labelled(m, dict(kind=BAFieldConstants.ORDERBOOK, **{BAFieldConstants.BIDS: [], BAFieldConstants.ASKS: [], BAFieldConstants.TS: None, BAVocabularyConstants.FLAG_CACHED: False, BAFieldConstants.AGE_S: None, BAFieldConstants.PENDING: True, BAFieldConstants.SUMMARY: None}))
    age_ms = now - (b.get(BAFieldConstants.TS) or now)
    return _labelled(m, dict(b, kind=BAFieldConstants.ORDERBOOK, **{BAVocabularyConstants.FLAG_CACHED: age_ms > interval_ms, BAFieldConstants.AGE_S: round(age_ms / 1000, 1), BAFieldConstants.PENDING: False, BAFieldConstants.SUMMARY: _summary(dict(b, kind=BAFieldConstants.ORDERBOOK))}))
