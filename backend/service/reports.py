"""Arbitrage reports: scan the stored quote history of a user's watchlist for a period and save what was found.
A sample counts as a hit when a buy->sell route's net gap (gross minus both taker fees, the CURRENT fees, frozen into the report) is above
min_net_bps. Time is counted in collector cycles: one hit = one cycle = the median spacing of the pair's samples in the period, so
availability is only as exact as the collector interval; a gap of more than 2.5 cycles between samples (collector off) ends a streak."""
import statistics, time
from datetime import datetime

from ..repository import quotes, reports as repo, settings, users, watchlist
from . import costs, validation as v
from .dashboard import route_net

GAP_FACTOR = 2.5


class _Run:
    """Hits of one thing (a route, or a whole pair): totals plus the current and longest consecutive streak."""
    def __init__(self): self.hits, self.sum, self.max, self.first, self.last, self.longest_ms, self.prev_i, self.prev_ts, self.cur, self.windows = 0, 0.0, None, None, None, 0, -2, None, None, []

    def hit(self, i, ts, net, tag, period_ms, limit_ms):
        if not (self.prev_i == i - 1 and ts - self.prev_ts <= limit_ms):          # a new streak starts
            if self.cur: self.windows.append(self.cur)
            self.cur = dict(start_ts=ts, end_ts=ts, max_net_bps=net, best_route=tag)
        self.cur["end_ts"] = ts
        if net > self.cur["max_net_bps"]: self.cur.update(max_net_bps=net, best_route=tag)
        self.longest_ms = max(self.longest_ms, ts - self.cur["start_ts"] + period_ms)
        self.hits += 1; self.sum += net; self.prev_i, self.prev_ts = i, ts
        self.first = ts if self.first is None else self.first; self.last = ts
        if self.max is None or net > self.max: self.max = net

    def close(self):
        if self.cur: self.windows.append(self.cur); self.cur = None


def _analyse(w, markets, rows, thr, fallback_s, max_windows):
    """One watchlist row -> the pair's report entry, or None when it has no samples / no hits. Also returns the sample count."""
    by_ts = {}
    for r in rows: by_ts.setdefault(r["ts"], {})[r["pair_market_id"]] = r
    tss = sorted(by_ts)
    if not tss: return None, 0
    diffs = [b - a for a, b in zip(tss, tss[1:])]
    period_ms = max(1000.0, statistics.median(diffs) if diffs else fallback_s * 1000); limit_ms = period_ms * GAP_FACTOR
    fee = {m["id"]: costs.all_in_bps(m) for m in markets}; label = {m["id"]: f"{m['exchange']} {m['market_type']}" for m in markets}
    routes, pair = {}, _Run()
    for i, ts in enumerate(tss):
        row = by_ts[ts]; best = None
        for a in row:
            for b in row:
                if a == b: continue
                n = route_net(dict(row[a], fee_taker_bps=fee[a]), dict(row[b], fee_taker_bps=fee[b]))
                if not n or n[1] <= thr: continue
                net = n[1]; tag = f"buy {label[a]} → sell {label[b]}"
                routes.setdefault((a, b), _Run()).hit(i, ts, net, tag, period_ms, limit_ms)
                if best is None or net > best[0]: best = (net, tag)
        if best: pair.hit(i, ts, best[0], best[1], period_ms, limit_ms)
    if not pair.hits: return None, len(tss)
    pair.close()
    for r in routes.values(): r.close()
    top = sorted(pair.windows, key=lambda x: -(x["end_ts"] - x["start_ts"]))[:max_windows]
    sec = lambda ms: round(ms / 1000, 1)
    route_rows = [dict(buy_label=label[a], sell_label=label[b], buy_fee_bps=fee[a], sell_fee_bps=fee[b], hits=r.hits, max_net_bps=round(r.max, 2), avg_net_bps=round(r.sum / r.hits, 2),
                       first_seen=r.first, last_seen=r.last, available_s=sec(r.hits * period_ms), longest_s=sec(r.longest_ms)) for (a, b), r in routes.items()]
    best_route = max(pair.windows, key=lambda x: x["max_net_bps"])["best_route"]
    return dict(pair_id=w.pair_id, pair=w.pair, samples=len(tss), hits=pair.hits, max_net_bps=round(pair.max, 2), avg_net_bps=round(pair.sum / pair.hits, 2),
                first_seen=pair.first, last_seen=pair.last, available_s=sec(pair.hits * period_ms), longest_s=sec(pair.longest_ms), windows=len(pair.windows), best_route=best_route,
                routes=sorted(route_rows, key=lambda r: -r["max_net_bps"]),
                window_list=[dict(x, max_net_bps=round(x["max_net_bps"], 2), duration_s=sec(x["end_ts"] - x["start_ts"] + period_ms)) for x in sorted(top, key=lambda x: x["start_ts"])]), len(tss)


def _period(minutes, from_ts, to_ts, now_ms):
    days = settings.value("collector.history_days"); cap = days * 1440          # nothing older than the retention exists
    if from_ts is not None or to_ts is not None:
        if from_ts is None or to_ts is None: raise ValueError("give both from_ts and to_ts, or minutes")
        if to_ts <= from_ts: raise ValueError("the period must end after it starts")
        return int(from_ts), int(to_ts)
    minutes = 1440 if minutes is None else minutes
    if not 1 <= minutes <= cap: raise ValueError(f"the period must be between 1 minute and {days} days: price history is kept {days} days (change it in Admin > Settings)")
    return now_ms - minutes * 60_000, now_ms


def create(user_id, name=None, minutes=None, from_ts=None, to_ts=None, min_net_bps=0.0):
    if not users.get(user_id): raise LookupError(f"user {user_id} not found")
    if not -1000 <= min_net_bps <= 100000: raise ValueError("min_net_bps must be between -1000 and 100000")
    frm, to = _period(minutes, from_ts, to_ts, int(time.time() * 1000))
    name = v.text(name, "name") if name else "Report " + datetime.now().strftime("%Y-%m-%d %H:%M")
    ws = watchlist.list_all(user_id); out, samples = [], 0
    for w in ws:
        ms = [m for m in quotes.pair_markets(w.pair_id) if m["exchange_id"] in w.exchange_ids]
        entry, n = _analyse(w, ms, quotes.history_rows_between([m["id"] for m in ms], frm, to), min_net_bps,
                            settings.value("collector.interval_s"), settings.value("reports.max_windows"))
        samples += n
        if entry: out.append(entry)
    if not samples:
        raise ValueError(f"no stored quotes in that period for this user's watchlist (history is kept {settings.value('collector.history_days')} days, "
                         "and only for pairs on a watchlist while the collector runs)")
    return repo.get(repo.save(user_id, name, frm, to, min_net_bps, len(ws), samples, out))


def list_reports(user_id=None): return repo.list_all(user_id)


def get(rid):
    r = repo.get(rid)
    if not r: raise LookupError(f"report {rid} not found")
    return r


def delete(rid): repo.delete(rid); return {"deleted": rid}
