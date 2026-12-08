"""Gap maths: buy on exchange A at its ask, sell on exchange B at its bid, minus both taker fees."""
import time
from dataclasses import asdict

from ..engine import collector, feeds
from ..engine.graph import buy_edge, evaluate, market_edges, sell_edge
from ..repository import quotes, settings, users, watchlist
from . import costs, triangular
from ..strings import T
from ..util.errors import NotFound


def _edges(m, base="BASE", quote="QUOTE", now_ms=None):
    """The buy and sell edges of a market dict {bid, ask, price, depths, fee_taker_bps, gas_bps?, fetched_at?, max_age_s?}: the cross-venue gap is a 2-edge cycle
    on the shared evaluator (engine/graph), so it is the same arithmetic the triangular and DEX-cycle detectors use."""
    age = m.get("max_age_s")
    return market_edges(m, base, quote, fee_bps=m["fee_taker_bps"], gas_bps=m.get("gas_bps", 0.0), ts=m.get("fetched_at"), max_age_ms=age * 1000 if age else None)


def route_net(a, b):
    """(gross_bps, net_bps) of buying on `a` and selling on `b`, or None when a price is missing. Each side needs ask/bid/price and fee_taker_bps (plus gas_bps,
    default 0, for a DEX market). Net = gross minus both sides' fee and gas in bps (the additive convention history and reports always used)."""
    buy = buy_edge(a, "BASE", "QUOTE", a["fee_taker_bps"], a.get("gas_bps", 0.0)); sell = sell_edge(b, "BASE", "QUOTE", b["fee_taker_bps"], b.get("gas_bps", 0.0))
    if not buy or not sell: return None
    r = evaluate((buy, sell))
    return r.gross_bps, r.net_bps


def _routes(markets, min_gap, assets=("BASE", "QUOTE"), now_ms=None):
    """Every buy-on-A / sell-on-B route of the markets of one pair, ranked by net gap. `assets` = (base, quote) of the pair; with `now_ms` an edge older than its
    market's limit makes the route unusable (it is left out)."""
    edges = {id(m): _edges(m, *assets) for m in markets}
    out = []
    for a in markets:
        for b in markets:
            if a is b: continue
            buy, sell = edges[id(a)][0], edges[id(b)][1]
            if not buy or not sell: continue
            r = evaluate((buy, sell), now_ms)
            if not r.ok: continue
            out.append(dict(buy=a["label"], sell=b["label"], gross_bps=round(r.gross_bps, 2), net_bps=round(r.net_bps, 2),
                            coins=None if r.executable_start is None else round(r.executable_start * buy.rate, 12), alert=r.net_bps >= min_gap))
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
                   bid=m["bid"], ask=m["ask"], price=m["price"], bid_depth=m["bid_depth"], ask_depth=m["ask_depth"], fetched_at=m["fetched_at"], source=m["source"],
                   route=m["route"], impact_bps=m["impact_bps"], gas_bps=costs.gas_bps(m), max_age_s=costs.max_age_s(m))      # route / impact: what a DEX quote says about itself; gas: folded into the net gap
              for m in map(_live, quotes.markets_with_quotes(w.pair_id)) if m["exchange_id"] in w.exchange_ids]
        now = int(time.time() * 1000)
        for m in ms: m["stale"] = bool(m["fetched_at"] and m["max_age_s"] and now - m["fetched_at"] > m["max_age_s"] * 1000)        # shown, but not used for gaps or alerts
        base, _, quote = w.pair.partition("/")
        routes = _routes([m for m in ms if m["fetched_at"] and not m["stale"]], w.min_gap_bps, (base, quote), now)
        out.append(asdict(w) | {"markets": ms, "routes": routes, "best": routes[0] if routes else None})
    return out


def dashboard(user_id):
    if not users.get(user_id): raise NotFound(T.errors.dashboard.userNotFound, user_id=user_id)
    return {"state": collector.snapshot(), "watches": watch_view(user_id), "triangles": triangular.view(user_id)}
