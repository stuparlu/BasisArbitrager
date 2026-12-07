"""Live view of one market: an order book fetched on demand through its adapter (cached a few seconds, nothing stored), or for a DEX the latest quote the
collector stored (a DEX has no order book, and the live view never calls the venue)."""
import time

from ..engine import exchanges as adapters
from ..engine.feeds import feeds
from ..repository import quotes

from ..repository import settings

BOOK_TTL = {"orderbook": "book.ttl_orderbook_s", "quote": "book.ttl_orderbook_s"}          # settings keys: how long a view is cached / how often a pushed view is read again
_cache = {}


def _summary(b):
    if b["kind"] == "orderbook": bid, ask = (b["bids"][0][0] if b["bids"] else None), (b["asks"][0][0] if b["asks"] else None)
    else: bid, ask = b["bid"], b["ask"]
    mid = (bid + ask) / 2 if bid and ask else (bid or ask)
    return dict(bid=bid, ask=ask, mid=mid, spread_bps=round((ask - bid) / mid * 1e4, 2) if bid and ask else None)


def _stored_quote(m):
    """A DEX market: its latest stored quote (what the collector got from the venue); no request is made."""
    q = quotes.latest_quote(m["id"])
    if not q or not (q["bid"] and q["ask"]): raise ValueError("no quote is stored for this market yet: the collector fetches it only while the market is on a watchlist and the collector is on")
    a = adapters.get(m["exchange"])
    return dict(kind="quote", bid=q["bid"], ask=q["ask"], fetched_at=q["fetched_at"], ts=q["fetched_at"], route=q["route"], impact_bps=q["impact_bps"], quote_usd=a.setting("quote_usd") if hasattr(a, "setting") else None, cached=False)


def _get_book(m, depth):
    if m["market_type"] == "dex": b = _stored_quote(m); return dict(b, summary=_summary(b))
    adapter = adapters.get(m["exchange"])
    if not adapter: raise ValueError(f"no order-book fetcher for exchange '{m['exchange']}' yet - add an adapter in backend/engine/exchanges/")
    depth = max(1, min(int(depth), settings.value("book.max_depth"))); key = (m["id"], depth); now = time.time()
    if adapter.streamable and (s := feeds.book(m, depth)): return dict(s, cached=False, summary=_summary(s))        # live over the exchange websocket, nothing to cache
    hit = _cache.get(key)
    if hit and now - hit[0] < settings.value(BOOK_TTL[hit[1]["kind"]]): return dict(hit[1], cached=True)
    b = adapter.book(m, depth); b["ts"] = int(now * 1000); b["cached"] = False; b["summary"] = _summary(b)
    _cache[key] = (now, b)
    if len(_cache) > settings.value("book.cache_entries"): _cache.clear()
    return b


def market_book(mid, depth=20):
    m = quotes.get_market(mid)
    if not m: raise LookupError(f"market {mid} not found")
    try: b = _get_book(m, depth)
    except (ValueError, LookupError): raise
    except Exception as e: raise RuntimeError(f"{type(e).__name__}: {e}")
    return b | {"market": {"id": m["id"], "pair": f"{m['base_symbol']}/{m['quote_symbol']}", "exchange": m["exchange"], "market_type": m["market_type"], "market_symbol": m["market_symbol"]}}
