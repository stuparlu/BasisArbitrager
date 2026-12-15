"""Arbitrage reports: scan the stored quote history of the user's opportunities (cross-exchange pairs AND triangular
loops) for a period and save what was found. A sample counts as a hit when a route's net gap (gross minus all fees, the
CURRENT fees, frozen into the report) passes the opportunity's own configured level. Time is counted in collector
cycles: one hit = one cycle = the median spacing of the opportunity's samples in the period, so availability is only as
exact as the collector interval; a gap of more than 2.5 cycles between samples (collector off) ends a streak."""
import statistics, time
from datetime import datetime

from ..repository import BAQuotesRepository as quotes
from ..repository import BAReportsRepository as repo
from ..repository import BASettingsRepository as settings
from ..repository import BAUsersRepository as users
from ..engine.opportunity.BAOpportunityLoader import load
from ..engine.monitoring.evaluation import evaluate, market_assets, market_edges, market_leg, market_names
from ..engine.monitoring.evaluation.BAEvaluationTriangleFinder import find_triangles, triangle_key
from . import BACostsService as costs
from . import BAValidationService as v
from .BADashboardService import route_net
from ..common.constants.BACommonConstants import BACommonConstants
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BAPatternConstants import BAPatternConstants

GAP_FACTOR = 2.5


class _Run:
    """Hits of one thing (a route, or a whole pair): totals plus the current and longest consecutive streak."""
    def __init__(self): self.hits, self.sum, self.max, self.first, self.last, self.longest_ms, self.prev_i, self.prev_ts, self.cur, self.windows = 0, 0.0, None, None, None, 0, -2, None, None, []

    def hit(self, i, ts, net, tag, period_ms, limit_ms):
        if not (self.prev_i == i - 1 and ts - self.prev_ts <= limit_ms):          # a new streak starts
            if self.cur: self.windows.append(self.cur)
            self.cur = dict(start_ts=ts, end_ts=ts, max_net_bps=net, best_route=tag)
        self.cur[BAFieldConstants.END_TS] = ts
        if net > self.cur[BAFieldConstants.MAX_NET_BPS]: self.cur.update(max_net_bps=net, best_route=tag)
        self.longest_ms = max(self.longest_ms, ts - self.cur[BAFieldConstants.START_TS] + period_ms)
        self.hits += 1; self.sum += net; self.prev_i, self.prev_ts = i, ts
        self.first = ts if self.first is None else self.first; self.last = ts
        if self.max is None or net > self.max: self.max = net

    def close(self):
        if self.cur: self.windows.append(self.cur); self.cur = None


def _analyse(w, markets, rows, fallback_s, max_windows):
    """One cross-exchange opportunity -> the pair's report entry, or None when it has no samples / no hits. Also returns
    the sample count. The threshold is the opportunity's configured level (`w.min_net_bps`), frozen into the entry."""
    thr = w.min_net_bps
    by_ts = {}
    for r in rows: by_ts.setdefault(r[BAFieldConstants.TS], {})[r[BAFieldConstants.PAIR_MARKET_ID]] = r
    tss = sorted(by_ts)
    if not tss: return None, 0
    diffs = [b - a for a, b in zip(tss, tss[1:])]
    period_ms = max(1000.0, statistics.median(diffs) if diffs else fallback_s * 1000); limit_ms = period_ms * GAP_FACTOR
    fee = {m[BAFieldConstants.ID]: costs.all_in_bps(m) for m in markets}; label = {m[BAFieldConstants.ID]: f"{m[BAFieldConstants.EXCHANGE]}{BAPatternConstants.SPACE}{m[BAFieldConstants.MARKET_TYPE]}" for m in markets}
    routes, pair = {}, _Run()
    for i, ts in enumerate(tss):
        row = by_ts[ts]; best = None
        for a in row:
            for b in row:
                if a == b: continue
                n = route_net(dict(row[a], fee_taker_bps=fee[a]), dict(row[b], fee_taker_bps=fee[b]))
                if not n or n[1] <= thr: continue
                net = n[1]; tag = BACommonConstants.common.route.buySell.fill(buy=label[a], sell=label[b])
                routes.setdefault((a, b), _Run()).hit(i, ts, net, tag, period_ms, limit_ms)
                if best is None or net > best[0]: best = (net, tag)
        if best: pair.hit(i, ts, best[0], best[1], period_ms, limit_ms)
    if not pair.hits: return None, len(tss)
    pair.close()
    for r in routes.values(): r.close()
    top = sorted(pair.windows, key=lambda x: -(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS]))[:max_windows]
    sec = lambda ms: round(ms / 1000, 1)
    route_rows = [dict(buy_label=label[a], sell_label=label[b], buy_fee_bps=fee[a], sell_fee_bps=fee[b], hits=r.hits, max_net_bps=round(r.max, 2), avg_net_bps=round(r.sum / r.hits, 2),
                       first_seen=r.first, last_seen=r.last, available_s=sec(r.hits * period_ms), longest_s=sec(r.longest_ms)) for (a, b), r in routes.items()]
    best_route = max(pair.windows, key=lambda x: x[BAFieldConstants.MAX_NET_BPS])[BAFieldConstants.BEST_ROUTE]
    return dict(pair_id=w.pair_id, pair=w.pair, min_net_bps=w.min_net_bps, samples=len(tss), hits=pair.hits, max_net_bps=round(pair.max, 2), avg_net_bps=round(pair.sum / pair.hits, 2),
                first_seen=pair.first, last_seen=pair.last, available_s=sec(pair.hits * period_ms), longest_s=sec(pair.longest_ms), windows=len(pair.windows), best_route=best_route,
                routes=sorted(route_rows, key=lambda r: -r[BAFieldConstants.MAX_NET_BPS]),
                window_list=[dict(x, max_net_bps=round(x[BAFieldConstants.MAX_NET_BPS], 2), duration_s=sec(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS] + period_ms)) for x in sorted(top, key=lambda x: x[BAFieldConstants.START_TS])]), len(tss)


def analyse_triangle(w, ms, rows, fallback_s):
    """Every direction of one triangular opportunity over stored quote_history rows (pure computation: no SQL, no I/O).
    `ms` = {market_id: market dict}; `rows` = [{pair_market_id, ts, bid, ask, price}]; the threshold is the opportunity's
    configured level (`w.min_net_bps`); costs are all-in (taker + gas). -> None when there are no rows or no triangle;
    else a dict from BAFieldConstants: TSS, BY_TS, PERIOD_MS, LIMIT_MS, NAMES, LEGS (picked order), AGG (closed _Run of
    the opportunity), DIRECTIONS [{KEY, PATH, LEGS, SIDES, FEES, SERIES, RUN, BEST, TOTAL, N}]."""
    by_ts = {}
    for r in rows: by_ts.setdefault(r[BAFieldConstants.TS], {})[r[BAFieldConstants.PAIR_MARKET_ID]] = r
    tss = sorted(by_ts)
    if not tss: return None
    start = market_assets(ms[w.market_1_id])[1] if w.market_1_id in ms else None
    names = {k: v for m in ms.values() for k, v in market_names(m).items()}
    shape = [e for m in ms.values() for e in market_edges(dict(m, bid=1.0, ask=1.0), *market_assets(m))]
    tris = find_triangles(shape, start, settings.value(BASettingKeyConstants.TRI_MAX_TRIANGLES))
    if not tris: return None
    diffs = [b - a for a, b in zip(tss, tss[1:])]
    period_ms = max(1000.0, statistics.median(diffs) if diffs else fallback_s * 1000); limit_ms = period_ms * GAP_FACTOR
    thr = w.min_net_bps; fee = {mid: costs.all_in_bps(m) for mid, m in ms.items()}
    directions = []
    for t in tris:
        key = triangle_key(t)
        path = BAPatternConstants.ARROW.join([names.get(t[0].from_asset, t[0].from_asset)] + [names.get(e.to_asset, e.to_asset) for e in t])
        run, best, total, n, series = _Run(), None, 0.0, 0, []
        for i, ts in enumerate(tss):
            row, edges = by_ts[ts], []
            for e in t:
                q = row.get(e.market_id)
                price = (q[BAFieldConstants.ASK] if e.side == BAVocabularyConstants.BUY else q[BAFieldConstants.BID]) or q[BAFieldConstants.PRICE] if q else None
                if not price: break
                edges.append(e._replace(rate=1 / price if e.side == BAVocabularyConstants.BUY else price, fee_bps=fee[e.market_id], gas_bps=0.0, ts=ts))
            else:
                net = evaluate(edges, compound=True).net_bps; n += 1; total += net; best = net if best is None or net > best else best
                series.append(net)
                if net >= thr: run.hit(i, ts, net, path, period_ms, limit_ms)
                continue
            series.append(None)
        run.close()
        directions.append({BAFieldConstants.KEY: key, BAFieldConstants.PATH: path, BAFieldConstants.LEGS: [market_leg(ms[e.market_id]) for e in t],
                           BAFieldConstants.SIDES: [e.side for e in t], BAFieldConstants.FEES: [fee[e.market_id] for e in t],
                           BAFieldConstants.SERIES: series, BAFieldConstants.RUN: run, BAFieldConstants.BEST: best,
                           BAFieldConstants.TOTAL: total, BAFieldConstants.N: n})
    agg = _Run()
    for i, ts in enumerate(tss):
        best_hit = None
        for d in directions:
            net = d[BAFieldConstants.SERIES][i]
            if net is None or net < thr: continue
            if best_hit is None or net > best_hit[0]: best_hit = (net, d[BAFieldConstants.PATH])
        if best_hit: agg.hit(i, ts, best_hit[0], best_hit[1], period_ms, limit_ms)
    agg.close()
    legs = [market_leg(ms[i]) for i in (w.market_1_id, w.market_2_id, w.market_3_id) if i in ms]
    return {BAFieldConstants.TSS: tss, BAFieldConstants.BY_TS: by_ts, BAFieldConstants.PERIOD_MS: period_ms, BAFieldConstants.LIMIT_MS: limit_ms,
            BAFieldConstants.NAMES: names, BAFieldConstants.LEGS: legs, BAFieldConstants.DIRECTIONS: directions, BAFieldConstants.AGG: agg}


def _analyse_triangle(w, ms, rows, fallback_s, max_windows):
    """One triangular opportunity -> its report entry, or None when it has no samples / no hits. Also returns the sample count."""
    a = analyse_triangle(w, ms, rows, fallback_s)
    if not a: return None, 0
    tss, period_ms, agg = a[BAFieldConstants.TSS], a[BAFieldConstants.PERIOD_MS], a[BAFieldConstants.AGG]
    if not agg.hits: return None, len(tss)
    sec = lambda ms_: round(ms_ / 1000, 1)
    routes = []
    for d in a[BAFieldConstants.DIRECTIONS]:
        r = d[BAFieldConstants.RUN]
        if not r.hits: continue
        routes.append(dict(path=d[BAFieldConstants.PATH], legs=[dict(label=lab, side=sd, fee_bps=round(fx, 3)) for lab, sd, fx in zip(d[BAFieldConstants.LEGS], d[BAFieldConstants.SIDES], d[BAFieldConstants.FEES])],
                           hits=r.hits, max_net_bps=round(r.max, 2), avg_net_bps=round(r.sum / r.hits, 2), first_seen=r.first, last_seen=r.last,
                           available_s=sec(r.hits * period_ms), longest_s=sec(r.longest_ms)))
    routes.sort(key=lambda x: -x[BAFieldConstants.MAX_NET_BPS])
    top = sorted(agg.windows, key=lambda x: -(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS]))[:max_windows]
    return dict(opportunity_id=w.id, exchange=w.exchange, legs=a[BAFieldConstants.LEGS], min_net_bps=w.min_net_bps, samples=len(tss), hits=agg.hits,
                max_net_bps=round(agg.max, 2), avg_net_bps=round(agg.sum / agg.hits, 2), first_seen=agg.first, last_seen=agg.last,
                available_s=sec(agg.hits * period_ms), longest_s=sec(agg.longest_ms), windows=len(agg.windows),
                best_route=max(agg.windows, key=lambda x: x[BAFieldConstants.MAX_NET_BPS])[BAFieldConstants.BEST_ROUTE],
                routes=routes,
                window_list=[dict(x, max_net_bps=round(x[BAFieldConstants.MAX_NET_BPS], 2), duration_s=sec(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS] + period_ms)) for x in sorted(top, key=lambda x: x[BAFieldConstants.START_TS])]), len(tss)


def _period(minutes, from_ts, to_ts, now_ms):
    days = settings.value(BASettingKeyConstants.COLLECTOR_HISTORY_DAYS); cap = days * 1440          # nothing older than the retention exists
    if from_ts is not None or to_ts is not None:
        if from_ts is None or to_ts is None: raise BABadRequestError(BAErrorsConstants.errors.reports.needBothOrMinutes)
        if to_ts <= from_ts: raise BABadRequestError(BAErrorsConstants.errors.reports.periodOrder)
        return int(from_ts), int(to_ts)
    minutes = 1440 if minutes is None else minutes
    if not 1 <= minutes <= cap: raise BABadRequestError(BAErrorsConstants.errors.reports.periodRange, days=days)
    return now_ms - minutes * 60_000, now_ms


def create(user_id, name=None, minutes=None, from_ts=None, to_ts=None):
    """Scan every opportunity of `user_id` (cross and triangular, enabled or not) at its own configured level, save the snapshot."""
    if not users.get(user_id): raise BANotFoundError(BAErrorsConstants.errors.reports.userNotFound, user_id=user_id)
    frm, to = _period(minutes, from_ts, to_ts, int(time.time() * 1000))
    name = v.text(name, BAErrorsConstants.errors.common.what.name) if name else BACommonConstants.common.report.defaultName.fill(time=datetime.now().strftime(BAHttpConstants.DATETIME_MINUTE))
    interval, max_windows = settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S), settings.value(BASettingKeyConstants.REPORTS_MAX_WINDOWS)
    ws = load(user_id, enabled_only=False, type=BAVocabularyConstants.CROSS); out, samples = [], 0
    for w in ws:
        ms = [m for m in quotes.pair_markets(w.pair_id) if m[BAFieldConstants.EXCHANGE_ID] in w.exchange_ids]
        entry, n = _analyse(w, ms, quotes.history_rows_between([m[BAFieldConstants.ID] for m in ms], frm, to), interval, max_windows)
        samples += n
        if entry: out.append(entry)
    tw = load(user_id, enabled_only=False, type=BAVocabularyConstants.TRIANGULAR); tris = []
    for w in tw:
        ms = {m[BAFieldConstants.ID]: m for m in w.markets()}
        entry, n = _analyse_triangle(w, ms, quotes.history_rows_between(list(ms), frm, to), interval, max_windows)
        samples += n
        if entry: tris.append(entry)
    if not samples:
        raise BABadRequestError(BAErrorsConstants.errors.reports.noQuotes, days=settings.value(BASettingKeyConstants.COLLECTOR_HISTORY_DAYS))
    return repo.get(repo.save(user_id, name, frm, to, len(ws), len(tw), samples, out, tris))


def list_reports(user_id=None): return repo.list_all(user_id)


def get(rid):
    r = repo.get(rid)
    if not r: raise BANotFoundError(BAErrorsConstants.errors.reports.reportNotFound, rid=rid)
    return r


def delete(rid): repo.delete(rid); return {BAFieldConstants.DELETED: rid}
