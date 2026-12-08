"""Triangular opportunities: exactly three spot markets of ONE exchange. The collector, scheduler, feeds and quote
history serve those markets like any other; this service stores the user's pick, shows what the tracker found and derives
the history of found triangles from the stored quote history (nothing triangular is persisted but the event log)."""
import math, statistics

from ..engine import triangular
from ..engine.graph import evaluate, market_edges
from ..engine.graph.triangles import find_triangles, triangle_key
from ..repository import exchanges, quotes, settings, triangles as repo
from ..strings import T
from ..util.errors import BadRequest, NotFound


def _num(x, what, lo, hi):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not lo <= x <= hi: raise BadRequest(T.errors.triangular.numberRange, what=what, lo=f"{lo:g}", hi=f"{hi:g}")
    return float(x)


def _leg(m): return m["market_symbol"] or f"{m['base_symbol']}/{m['quote_symbol']}"


def _markets(ids):
    """The three markets, validated: different, spot, one exchange, one closed loop of three assets."""
    if len(ids) != 3 or len(set(ids)) != 3: raise BadRequest(T.errors.triangular.needThreeMarkets)
    ms = []
    for mid in ids:
        m = quotes.get_market(mid)
        if not m: raise BadRequest(T.errors.triangular.marketNotFound, mid=mid)
        ms.append(m)
    if any(m["market_type"] != "spot" for m in ms): raise BadRequest(T.errors.triangular.needSpot)
    if len({m["exchange_id"] for m in ms}) != 1: raise BadRequest(T.errors.triangular.oneExchange)
    assets = [a for m in ms for a in (m["base_symbol"], m["quote_symbol"])]
    if len(set(assets)) != 3 or any(assets.count(a) != 2 for a in set(assets)): raise BadRequest(T.errors.triangular.notLoop)
    return ms


def _view(w):
    ms = [m for m in (quotes.get_market(i) for i in w.market_ids) if m]
    return dict(id=w.id, user_id=w.user_id, exchange_id=w.exchange_id, exchange=w.exchange,
                market_1_id=w.market_1_id, market_2_id=w.market_2_id, market_3_id=w.market_3_id, market_ids=w.market_ids,
                markets=[dict(id=m["id"], label=_leg(m), market_symbol=m["market_symbol"], pair=f"{m['base_symbol']}/{m['quote_symbol']}") for m in ms],
                start_asset=ms[0]["quote_symbol"].upper() if ms else None,
                min_net_bps=w.min_net_bps, enabled=w.enabled, result=triangular.result(w.id))


def list_watches(user_id=None): return [_view(w) for w in repo.list_all(user_id)]


def view(user_id):
    """The block the dashboard push carries: the user's triangular opportunities with their latest result."""
    return dict(watches=list_watches(user_id))


def exchange_options():
    """Enabled centralised exchanges: [{id, name}] for the add form."""
    return [dict(id=e.id, name=e.name) for e in exchanges.list_all() if e.kind == "cex" and e.enabled]


def add_watch(user_id, exchange_id, market_ids, min_net_bps=0.0):
    ex = exchanges.get(exchange_id)
    if not ex: raise NotFound(T.errors.triangular.exchangeNotFound, exchange_id=exchange_id)
    if ex.kind != "cex": raise BadRequest(T.errors.triangular.needCex)
    ms = _markets(list(market_ids))
    if ms[0]["exchange_id"] != exchange_id: raise BadRequest(T.errors.triangular.oneExchange)
    return _view(repo.add(user_id, exchange_id, [m["id"] for m in ms], _num(min_net_bps, T.errors.common.what.minNetBps, -10000, 10000)))


def patch_watch(tid, min_net_bps=None, enabled=None):
    return _view(repo.update(tid, None if min_net_bps is None else _num(min_net_bps, T.errors.common.what.minNetBps, -10000, 10000), enabled))


def delete_watch(tid): repo.delete(tid); return {"deleted": tid}


def history(tid, minutes=1440):
    """When the triangle was at or above its level, over the stored quote history of its three markets: samples, hits,
    best/average net, availability and windows, exactly like a cross-exchange report. Costs are the current taker fees."""
    from .reports import GAP_FACTOR, _Run                  # reports imports the dashboard, which imports this module for its push block: import late
    w = repo.get(tid)
    if not w: raise NotFound(T.errors.triangular.watchNotFound, tid=tid)
    top = settings.value("history.max_minutes")
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= top: raise BadRequest(T.errors.triangular.minutesRange, top=top)
    ms = {m["id"]: m for m in (quotes.get_market(i) for i in w.market_ids) if m}
    start = ms[w.market_1_id]["quote_symbol"].upper() if ms else None
    shape = [e for m in ms.values() for e in market_edges(dict(m, bid=1.0, ask=1.0), m["base_symbol"].upper(), m["quote_symbol"].upper())]
    tris = find_triangles(shape, start, settings.value("tri.max_triangles"))
    by_ts = {}
    for r in quotes.history_rows(list(ms), minutes): by_ts.setdefault(r["ts"], {})[r["pair_market_id"]] = r
    tss = sorted(by_ts)
    out = dict(watch=_view(w) | dict(result=None), minutes=minutes, markets=len(ms), samples=len(tss), triangles=[])
    if not tss or not tris: return out
    diffs = [b - a for a, b in zip(tss, tss[1:])]
    period_ms = max(1000.0, statistics.median(diffs) if diffs else 5000.0); limit_ms = period_ms * GAP_FACTOR
    sec = lambda x: round(x / 1000, 1)
    for t in tris:
        run, best, total, n = _Run(), None, 0.0, 0
        for i, ts in enumerate(tss):
            row, path = by_ts[ts], []
            for e in t:
                q = row.get(e.market_id)
                price = (q["ask"] if e.side == "buy" else q["bid"]) or q["price"] if q else None
                if not price: break
                path.append(e._replace(rate=1 / price if e.side == "buy" else price, fee_bps=ms[e.market_id]["fee_taker_bps"] or 0.0, ts=ts))
            else:
                net = evaluate(path, compound=True).net_bps; n += 1; total += net; best = net if best is None or net > best else best
                if net >= w.min_net_bps: run.hit(i, ts, net, "", period_ms, limit_ms)
        if not n: continue
        run.close()
        wins = sorted(run.windows, key=lambda x: -(x["end_ts"] - x["start_ts"]))[:10]
        out["triangles"].append(dict(path=" → ".join([t[0].from_asset] + [e.to_asset for e in t]), key=triangle_key(t), legs=[_leg(ms[e.market_id]) for e in t], samples=n, hits=run.hits,
                                     max_net_bps=round(best, 2), avg_net_bps=round(total / n, 2), first_seen=run.first, last_seen=run.last, available_s=sec(run.hits * period_ms), longest_s=sec(run.longest_ms),
                                     windows=[dict(start_ts=x["start_ts"], end_ts=x["end_ts"], max_net_bps=round(x["max_net_bps"], 2), duration_s=sec(x["end_ts"] - x["start_ts"] + period_ms)) for x in sorted(wins, key=lambda x: x["start_ts"])]))
    out["triangles"] = sorted(out["triangles"], key=lambda r: -r["max_net_bps"])[:settings.value("tri.max_rows")]
    return out
