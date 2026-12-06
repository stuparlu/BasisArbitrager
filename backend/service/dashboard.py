"""Gap maths: buy on exchange A at its ask, sell on exchange B at its bid, minus both taker fees."""
import time
from dataclasses import asdict

from ..engine import collector, feeds
from ..repository import quotes, settings, users, watchlist


def route_net(a, b):
    """(gross_bps, net_bps) of buying on `a` and selling on `b`, or None when a price is missing. Each side needs ask/bid/price and fee_taker_bps."""
    ask = a["ask"] or a["price"]; bid = b["bid"] or b["price"]
    if not ask or not bid: return None
    g = (bid - ask) / ask * 1e4
    return g, g - a["fee_taker_bps"] - b["fee_taker_bps"]


def _routes(markets, min_gap):
    out = []
    for a in markets:
        for b in markets:
            if a is b: continue
            n = route_net(a, b)
            if not n: continue
            gross, net = n
            depths = [d for d in (a["ask_depth"], b["bid_depth"]) if d is not None]
            out.append(dict(buy=a["label"], sell=b["label"], gross_bps=round(gross, 2), net_bps=round(net, 2), coins=min(depths) if len(depths) == 2 else None, alert=net >= min_gap))
    return sorted(out, key=lambda r: -r["net_bps"])


def _live(m):
    """A market whose exchange feed is live shows the streamed quote (as of its last message) instead of the one stored at the last collector cycle.
    `source` says which it is: ws = the live streamed value, rest = the value the collector fetched (also what a stream that went stale falls back to)."""
    q = feeds.quote(m["id"])
    return dict(m, source="ws", bid=q["bid"], ask=q["ask"], price=q["price"], bid_depth=q["bid_depth"], ask_depth=q["ask_depth"], fetched_at=q["ts"]) if q else dict(m, source="rest")


def watch_view(user_id):
    """The user's watchlist rows with each watched market's latest quote and the buy/sell routes ranked by net gap."""
    out = []
    for w in watchlist.list_all(user_id):
        ms = [dict(id=m["id"], label=f"{m['exchange']} {m['market_type']}", exchange=m["exchange"], market_type=m["market_type"], market_symbol=m["market_symbol"], fee_taker_bps=m["fee_taker_bps"],
                   bid=m["bid"], ask=m["ask"], price=m["price"], bid_depth=m["bid_depth"], ask_depth=m["ask_depth"], fetched_at=m["fetched_at"], source=m["source"])
              for m in map(_live, quotes.markets_with_quotes(w.pair_id)) if m["exchange_id"] in w.exchange_ids]
        limit = settings.value("collector.max_quote_age_s") * 1000; now = int(time.time() * 1000)
        for m in ms: m["stale"] = bool(m["fetched_at"] and limit and now - m["fetched_at"] > limit)        # shown, but not used for gaps or alerts
        routes = _routes([m for m in ms if m["fetched_at"] and not m["stale"]], w.min_gap_bps)
        out.append(asdict(w) | {"markets": ms, "routes": routes, "best": routes[0] if routes else None})
    return out


def dashboard(user_id):
    if not users.get(user_id): raise LookupError(f"user {user_id} not found")
    return {"state": collector.snapshot(), "watches": watch_view(user_id)}
