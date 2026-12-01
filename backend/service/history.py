"""Chart data read from the stored quote_history."""
from dataclasses import asdict

from ..repository import pairs, quotes, settings, watchlist
from .dashboard import route_net


def _window(minutes, points):
    points = settings.value("history.default_points") if points is None else points
    return max(1, min(int(minutes), settings.value("history.max_minutes"))), max(20, min(int(points), settings.value("history.max_points")))


def market_history(mid, minutes=60, points=None):
    """Stored bid/ask/mid of ONE market over time (only watched markets have rows), downsampled to <= points."""
    minutes, points = _window(minutes, points)
    rows = quotes.market_history_rows(mid, minutes); total = len(rows)
    if total > points:
        k = -(-total // points); rows = [rows[i] for i in range(0, total, k)] + ([rows[-1]] if (total - 1) % k else [])
    mids = [r["price"] if r["price"] is not None else ((r["bid"] + r["ask"]) / 2 if r["bid"] and r["ask"] else None) for r in rows]
    return dict(ts=[r["ts"] for r in rows], bid=[r["bid"] for r in rows], ask=[r["ask"] for r in rows], mid=mids, raw_points=total)


def history(watch_id, minutes=60, points=None):
    """Mid price per market and net gap per buy/sell route over time for one watchlist row, downsampled to <= `points`
    (each bucket keeps the moment with the best net gap, so spikes survive). Fees are the CURRENT ones."""
    minutes, points = _window(minutes, points)
    w = watchlist.get(watch_id)
    if not w: raise LookupError(f"watch {watch_id} not found")
    ms = [m for m in quotes.pair_markets(w.pair_id) if m["exchange_id"] in w.exchange_ids]
    for m in ms: m["label"] = f"{m['exchange']} {m['market_type']}"
    by_ts = {}
    for r in quotes.history_rows([m["id"] for m in ms], minutes): by_ts.setdefault(r["ts"], {})[r["pair_market_id"]] = r
    fee = {m["id"]: m["fee_taker_bps"] for m in ms}; name = {m["id"]: m["label"] for m in ms}
    pts = []
    for ts in sorted(by_ts):
        row = by_ts[ts]; routes = {}
        for a in row:
            for b in row:
                if a == b: continue
                n = route_net(dict(row[a], fee_taker_bps=fee[a]), dict(row[b], fee_taker_bps=fee[b]))
                if n: routes[f"buy {name[a]} → sell {name[b]}"] = round(n[1], 2)
        pts.append((ts, row, routes, max(routes.values()) if routes else None))
    total = len(pts)
    if total > points:
        k = -(-total // points); pts = [max(pts[i:i + k], key=lambda p: -1e9 if p[3] is None else p[3]) for i in range(0, total, k)]
    names = sorted({r for p in pts for r in p[2]})
    prices = {name[m["id"]]: [(lambda r: None if not r else (r["price"] if r["price"] is not None else (r["bid"] + r["ask"]) / 2))(p[1].get(m["id"])) for p in pts] for m in ms}
    best = [p[3] for p in pts]; vals = [v for v in best if v is not None]
    stats = dict(points=len(pts), raw_points=total, from_ts=pts[0][0] if pts else None, to_ts=pts[-1][0] if pts else None,
                 max_net=max(vals) if vals else None, min_net=min(vals) if vals else None,
                 pct_above=round(100 * sum(v >= w.min_gap_bps for v in vals) / len(vals), 1) if vals else None)
    return dict(watch=asdict(w), markets=[{"id": m["id"], "label": m["label"], "fee_taker_bps": m["fee_taker_bps"], "enabled": bool(m["enabled"])} for m in ms], ts=[p[0] for p in pts], prices=prices,
                routes={n: [p[2].get(n) for p in pts] for n in names}, best=best, min_gap_bps=w.min_gap_bps, stats=stats)
