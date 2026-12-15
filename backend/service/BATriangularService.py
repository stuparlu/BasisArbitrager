"""Triangular opportunities: exactly three markets of ONE exchange (any market type: spot, perp or dex). The collector, scheduler and quote
history serve those markets like any other; this service stores the user's pick, shows what the tracker found and derives
the history of found triangles from the stored quote history (nothing triangular is persisted but the event log)."""
import math, time

from ..engine import triangular
from ..engine.monitoring.evaluation import market_assets, market_leg
from ..repository import BAExchangesRepository as exchanges
from ..repository import BAQuotesRepository as quotes
from ..repository import BASettingsRepository as settings
from ..engine.opportunity.BAOpportunityLoader import get, load
from ..repository import BATriangularRepository as repo
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def _num(x, what, lo, hi):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not lo <= x <= hi: raise BABadRequestError(BAErrorsConstants.errors.triangular.numberRange, what=what, lo=f"{lo:g}", hi=f"{hi:g}")
    return float(x)


def _markets(ids):
    """The three markets, validated: different, one exchange, one closed loop of three assets (spot, perp or dex alike)."""
    if len(ids) != 3 or len(set(ids)) != 3: raise BABadRequestError(BAErrorsConstants.errors.triangular.needThreeMarkets)
    ms = []
    for mid in ids:
        m = quotes.get_market(mid)
        if not m: raise BABadRequestError(BAErrorsConstants.errors.triangular.marketNotFound, mid=mid)
        ms.append(m)
    if len({m[BAFieldConstants.EXCHANGE_ID] for m in ms}) != 1: raise BABadRequestError(BAErrorsConstants.errors.triangular.oneExchange)
    assets = [a for m in ms for a in market_assets(m)]                                             # token keys for a dex leg, symbols otherwise
    if len(set(assets)) != 3 or any(assets.count(a) != 2 for a in set(assets)): raise BABadRequestError(BAErrorsConstants.errors.triangular.notLoop)
    return ms


def list_watches(user_id=None):
    """The user's triangular opportunities, each as its object's view()."""
    return [o.view() for o in load(user_id, enabled_only=False, type=BAVocabularyConstants.TRIANGULAR)]


def view(user_id):
    """The block the dashboard push carries: the user's triangular opportunities with their latest result."""
    return dict(watches=list_watches(user_id))


def exchange_options():
    """Enabled exchanges: [{id, name}] for the add form. Any kind: a triangle is three markets of one venue, whatever their type."""
    return [dict(id=e.id, name=e.name) for e in exchanges.list_all() if e.enabled]


def add_watch(user_id, exchange_id, market_ids, min_net_bps=0.0):
    ex = exchanges.get(exchange_id)
    if not ex: raise BANotFoundError(BAErrorsConstants.errors.triangular.exchangeNotFound, exchange_id=exchange_id)
    ms = _markets(list(market_ids))
    if ms[0][BAFieldConstants.EXCHANGE_ID] != exchange_id: raise BABadRequestError(BAErrorsConstants.errors.triangular.oneExchange)
    return get(repo.add(user_id, exchange_id, [m[BAFieldConstants.ID] for m in ms], _num(min_net_bps, BAErrorsConstants.errors.common.what.minNetBps, -10000, 10000))[BAFieldConstants.ID]).view()


def patch_watch(tid, min_net_bps=None, enabled=None):
    repo.update(tid, None if min_net_bps is None else _num(min_net_bps, BAErrorsConstants.errors.common.what.minNetBps, -10000, 10000), enabled)
    return get(tid).view()


def delete_watch(tid): repo.delete(tid); return {BAFieldConstants.DELETED: tid}


def history(tid, minutes=1440, points=None, from_ts=None, to_ts=None):
    """Charts and tables of one triangular opportunity over the stored quote history of its three legs: the mid price of every leg and
    the net gap of every triangle per moment (the same `evaluate(compound=True)` the tracker uses, current all-in costs: taker fee
    plus DEX gas), downsampled to <= `points` keeping the moment with the best net; plus the triangles' summary and the windows they
    were available in, from the RAW rows, exactly like a cross-exchange report. Window: the last `minutes` (capped by
    history.max_minutes), or an explicit from_ts..to_ts in unix ms (not capped; `to_ts` in the future is clamped to now)."""
    from .BAReportsService import analyse_triangle                  # reports imports the dashboard, which imports this module for its push block: import late
    w = get(tid)
    if not w: raise BANotFoundError(BAErrorsConstants.errors.triangular.watchNotFound, tid=tid)
    if (from_ts is None) != (to_ts is None): raise BABadRequestError(BAErrorsConstants.errors.history.needBothOrMinutes)
    top = settings.value(BASettingKeyConstants.HISTORY_MAX_MINUTES)
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= top: raise BABadRequestError(BAErrorsConstants.errors.triangular.minutesRange, top=top)
    points = settings.value(BASettingKeyConstants.HISTORY_DEFAULT_POINTS) if points is None else points
    points = max(20, min(int(points), settings.value(BASettingKeyConstants.HISTORY_MAX_POINTS)))
    ms = {m[BAFieldConstants.ID]: m for m in (quotes.get_market(i) for i in w.market_ids) if m}
    now_ms = int(time.time() * 1000)
    if from_ts is None: frm, to = now_ms - minutes * 60_000, now_ms; rows = quotes.history_rows(list(ms), minutes)
    else:
        frm, to = int(from_ts), min(int(to_ts), now_ms)
        if to <= frm: raise BABadRequestError(BAErrorsConstants.errors.history.windowOrder)
        rows = quotes.history_rows_between(list(ms), frm, to)
    first, last = quotes.history_bounds(list(ms))
    mid = lambda q: None if not q else q[BAFieldConstants.PRICE] if q[BAFieldConstants.PRICE] is not None else ((q[BAFieldConstants.BID] + q[BAFieldConstants.ASK]) / 2 if q[BAFieldConstants.BID] and q[BAFieldConstants.ASK] else None)
    a = analyse_triangle(w, ms, rows, 5.0)
    tss = a[BAFieldConstants.TSS] if a else sorted({r[BAFieldConstants.TS] for r in rows})
    out = dict(watch=w.view() | dict(result=None), minutes=minutes, markets=len(ms), samples=len(tss), triangles=[],
               ts=[], prices={}, routes={}, best=[], min_gap_bps=w.min_net_bps,
               stats=dict(points=0, raw_points=len(tss), from_ts=None, to_ts=None, max_net=None, min_net=None, pct_above=None),
               bounds=dict(first_ts=first, last_ts=last), window=dict(from_ts=frm, to_ts=to))
    if not a: return out
    by_ts, period_ms = a[BAFieldConstants.BY_TS], a[BAFieldConstants.PERIOD_MS]
    sec = lambda x: round(x / 1000, 1)
    series = {d[BAFieldConstants.PATH]: d[BAFieldConstants.SERIES] for d in a[BAFieldConstants.DIRECTIONS]}   # one net-gap series per direction of the loop
    for d in a[BAFieldConstants.DIRECTIONS]:
        n, run = d[BAFieldConstants.N], d[BAFieldConstants.RUN]
        if not n: continue
        wins = sorted(run.windows, key=lambda x: -(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS]))[:10]
        out[BAFieldConstants.TRIANGLES].append(dict(path=d[BAFieldConstants.PATH], key=d[BAFieldConstants.KEY], legs=d[BAFieldConstants.LEGS], samples=n, hits=run.hits,
                                     max_net_bps=round(d[BAFieldConstants.BEST], 2), avg_net_bps=round(d[BAFieldConstants.TOTAL] / n, 2), first_seen=run.first, last_seen=run.last, available_s=sec(run.hits * period_ms), longest_s=sec(run.longest_ms),
                                     windows=[dict(start_ts=x[BAFieldConstants.START_TS], end_ts=x[BAFieldConstants.END_TS], max_net_bps=round(x[BAFieldConstants.MAX_NET_BPS], 2), duration_s=sec(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS] + period_ms)) for x in sorted(wins, key=lambda x: x[BAFieldConstants.START_TS])]))
    out[BAFieldConstants.TRIANGLES] = sorted(out[BAFieldConstants.TRIANGLES], key=lambda r: -r[BAFieldConstants.MAX_NET_BPS])[:settings.value(BASettingKeyConstants.TRI_MAX_ROWS)]
    bests = [max((v for v in (s[i] for s in series.values()) if v is not None), default=None) for i in range(len(tss))]
    idx = list(range(len(tss)))
    if len(idx) > points:
        k = -(-len(idx) // points); pick = lambda chunk: max(chunk, key=lambda i: -1e9 if bests[i] is None else bests[i])
        idx = [pick(idx[i:i + k]) for i in range(0, len(idx), k)]
    out[BAFieldConstants.TS] = [tss[i] for i in idx]
    out[BAFieldConstants.PRICES] = {market_leg(m): [mid(by_ts[tss[i]].get(m[BAFieldConstants.ID])) for i in idx] for m in ms.values()}
    out[BAFieldConstants.ROUTES] = {name: [s[i] for i in idx] for name, s in series.items()}
    out[BAFieldConstants.BEST] = [bests[i] for i in idx]
    vals = [v for v in out[BAFieldConstants.BEST] if v is not None]
    out[BAFieldConstants.STATS] = dict(points=len(idx), raw_points=len(tss), from_ts=out[BAFieldConstants.TS][0] if idx else None, to_ts=out[BAFieldConstants.TS][-1] if idx else None,
                                       max_net=max(vals) if vals else None, min_net=min(vals) if vals else None,
                                       pct_above=round(100 * sum(v >= w.min_net_bps for v in vals) / len(vals), 1) if vals else None)
    return out
