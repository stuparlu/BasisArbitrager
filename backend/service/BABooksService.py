"""Live view of one market: an order book fetched on demand through its adapter (cached a few seconds, nothing stored), or for a DEX the latest quote the
collector stored (a DEX has no order book, and the live view never calls the venue)."""
import time

from ..engine import exchanges as adapters
from ..engine.feeds import feeds
from ..repository.BAQuotesRepository import BAQuotesRepository as quotes

from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError, BAUpstreamError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.constants.BAPatternConstants import BAPatternConstants

BOOK_TTL = {BAFieldConstants.ORDERBOOK: BASettingKeyConstants.BOOK_TTL_ORDERBOOK_S, BAFieldConstants.QUOTE: BASettingKeyConstants.BOOK_TTL_ORDERBOOK_S}          # settings keys: how long a view is cached / how often a pushed view is read again
_cache = {}


def _summary(b):
    if b[BAFieldConstants.KIND] == BAFieldConstants.ORDERBOOK: bid, ask = (b[BAFieldConstants.BIDS][0][0] if b[BAFieldConstants.BIDS] else None), (b[BAFieldConstants.ASKS][0][0] if b[BAFieldConstants.ASKS] else None)
    else: bid, ask = b[BAFieldConstants.BID], b[BAFieldConstants.ASK]
    mid = (bid + ask) / 2 if bid and ask else (bid or ask)
    return dict(bid=bid, ask=ask, mid=mid, spread_bps=round((ask - bid) / mid * 1e4, 2) if bid and ask else None)


def _stored_quote(m):
    """A DEX market: its latest stored quote (what the collector got from the venue); no request is made."""
    q = quotes.latest_quote(m[BAFieldConstants.ID])
    if not q or not (q[BAFieldConstants.BID] and q[BAFieldConstants.ASK]): raise BABadRequestError(BAErrorsConstants.errors.books.noQuote)
    a = adapters.get(m[BAFieldConstants.EXCHANGE])
    return dict(kind=BAFieldConstants.QUOTE, bid=q[BAFieldConstants.BID], ask=q[BAFieldConstants.ASK], fetched_at=q[BAFieldConstants.FETCHED_AT], ts=q[BAFieldConstants.FETCHED_AT], route=q[BAFieldConstants.ROUTE], impact_bps=q[BAFieldConstants.IMPACT_BPS], quote_usd=a.setting(BASettingKeyConstants.DEX_QUOTE_USD) if hasattr(a, BAFieldConstants.SETTING) else None, cached=False)


def _get_book(m, depth):
    if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.DEX: b = _stored_quote(m); return dict(b, summary=_summary(b))
    adapter = adapters.get(m[BAFieldConstants.EXCHANGE])
    if not adapter: raise BABadRequestError(BAErrorsConstants.errors.books.noFetcher, exchange=m[BAFieldConstants.EXCHANGE])
    depth = max(1, min(int(depth), settings.value(BASettingKeyConstants.BOOK_MAX_DEPTH))); key = (m[BAFieldConstants.ID], depth); now = time.time()
    if adapter.streamable and (s := feeds.book(m, depth)): return dict(s, cached=False, summary=_summary(s))        # live over the exchange websocket, nothing to cache
    hit = _cache.get(key)
    if hit and now - hit[0] < settings.value(BOOK_TTL[hit[1][BAFieldConstants.KIND]]): return dict(hit[1], cached=True)
    b = adapter.book(m, depth); b[BAFieldConstants.TS] = int(now * 1000); b[BAVocabularyConstants.FLAG_CACHED] = False; b[BAFieldConstants.SUMMARY] = _summary(b)
    _cache[key] = (now, b)
    if len(_cache) > settings.value(BASettingKeyConstants.BOOK_CACHE_ENTRIES): _cache.clear()
    return b


def market_book(mid, depth=20):
    m = quotes.get_market(mid)
    if not m: raise BANotFoundError(BAErrorsConstants.errors.books.marketNotFound, mid=mid)
    try: b = _get_book(m, depth)
    except (ValueError, LookupError): raise
    except Exception as e: raise BAUpstreamError(BAErrorsConstants.errors.books.fetchFailed, message=f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}")
    return b | {BAFieldConstants.MARKET: {BAFieldConstants.ID: m[BAFieldConstants.ID], BAFieldConstants.PAIR: f"{m[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{m[BAFieldConstants.QUOTE_SYMBOL]}", BAFieldConstants.EXCHANGE: m[BAFieldConstants.EXCHANGE], BAFieldConstants.MARKET_TYPE: m[BAFieldConstants.MARKET_TYPE], BAFieldConstants.MARKET_SYMBOL: m[BAFieldConstants.MARKET_SYMBOL]}}
