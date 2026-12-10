"""Triangular opportunities: exactly three markets of ONE exchange (any market type: spot, perp or dex). The collector, scheduler and quote
history serve those markets like any other; this service stores the user's pick, shows what the tracker found and derives
the history of found triangles from the stored quote history (nothing triangular is persisted but the event log)."""
import math, statistics

from ..engine import triangular
from ..engine.monitoring.evaluation import evaluate, market_assets, market_edges, market_leg, market_names
from ..engine.monitoring.evaluation.BAEvaluationTriangleFinder import find_triangles, triangle_key
from ..repository import BAExchangesRepository as exchanges
from ..repository import BAQuotesRepository as quotes
from ..repository import BASettingsRepository as settings
from ..repository import BATriangularRepository as repo
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def _num(x, what, lo, hi):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not lo <= x <= hi: raise BABadRequestError(BAErrorsConstants.errors.triangular.numberRange, what=what, lo=f"{lo:g}", hi=f"{hi:g}")
    return float(x)


def _leg(m): return market_leg(m)                    # symbols: a DEX pair is named by its token addresses, which nobody can read


def _addresses(m):
    """`chain:base/quote` for a market that has token addresses, '' for a plain CEX market (shown in the detail modal)."""
    base, quote = m.get(BAFieldConstants.BASE_ADDRESS), m.get(BAFieldConstants.QUOTE_ADDRESS)
    if not base: return BAPatternConstants.EMPTY
    return f"{m.get(BAFieldConstants.CHAIN)}{BAPatternConstants.COLON}{base}{BAPatternConstants.SLASH}{quote}"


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


def _view(w):
    ms = [m for m in (quotes.get_market(i) for i in w.market_ids) if m]
    return dict(id=w.id, user_id=w.user_id, exchange_id=w.exchange_id, exchange=w.exchange,
                market_1_id=w.market_1_id, market_2_id=w.market_2_id, market_3_id=w.market_3_id, market_ids=w.market_ids,
                markets=[dict(id=m[BAFieldConstants.ID], label=_leg(m), market_symbol=m[BAFieldConstants.MARKET_SYMBOL],
                              pair=f"{m[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{m[BAFieldConstants.QUOTE_SYMBOL]}",
                              addresses=_addresses(m)) for m in ms],
                start_asset=market_assets(ms[0])[1] if ms else None,
                start_label=market_names(ms[0]).get(market_assets(ms[0])[1]) if ms else None,
                min_net_bps=w.min_net_bps, enabled=w.enabled, result=triangular.result(w.id))


def list_watches(user_id=None): return [_view(w) for w in repo.list_all(user_id)]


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
    return _view(repo.add(user_id, exchange_id, [m[BAFieldConstants.ID] for m in ms], _num(min_net_bps, BAErrorsConstants.errors.common.what.minNetBps, -10000, 10000)))


def patch_watch(tid, min_net_bps=None, enabled=None):
    return _view(repo.update(tid, None if min_net_bps is None else _num(min_net_bps, BAErrorsConstants.errors.common.what.minNetBps, -10000, 10000), enabled))


def delete_watch(tid): repo.delete(tid); return {BAFieldConstants.DELETED: tid}


def history(tid, minutes=1440):
    """When the triangle was at or above its level, over the stored quote history of its three markets: samples, hits,
    best/average net, availability and windows, exactly like a cross-exchange report. Costs are the current taker fees."""
    from .BAReportsService import GAP_FACTOR, _Run                  # reports imports the dashboard, which imports this module for its push block: import late
    w = repo.get(tid)
    if not w: raise BANotFoundError(BAErrorsConstants.errors.triangular.watchNotFound, tid=tid)
    top = settings.value(BASettingKeyConstants.HISTORY_MAX_MINUTES)
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= top: raise BABadRequestError(BAErrorsConstants.errors.triangular.minutesRange, top=top)
    ms = {m[BAFieldConstants.ID]: m for m in (quotes.get_market(i) for i in w.market_ids) if m}
    start = market_assets(ms[w.market_1_id])[1] if ms else None
    names = {k: v for m in ms.values() for k, v in market_names(m).items()}          # asset key -> symbol for the path
    shape = [e for m in ms.values() for e in market_edges(dict(m, bid=1.0, ask=1.0), *market_assets(m))]
    tris = find_triangles(shape, start, settings.value(BASettingKeyConstants.TRI_MAX_TRIANGLES))
    by_ts = {}
    for r in quotes.history_rows(list(ms), minutes): by_ts.setdefault(r[BAFieldConstants.TS], {})[r[BAFieldConstants.PAIR_MARKET_ID]] = r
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
                price = (q[BAFieldConstants.ASK] if e.side == BAVocabularyConstants.BUY else q[BAFieldConstants.BID]) or q[BAFieldConstants.PRICE] if q else None
                if not price: break
                path.append(e._replace(rate=1 / price if e.side == BAVocabularyConstants.BUY else price, fee_bps=ms[e.market_id][BAFieldConstants.FEE_TAKER_BPS] or 0.0, ts=ts))
            else:
                net = evaluate(path, compound=True).net_bps; n += 1; total += net; best = net if best is None or net > best else best
                if net >= w.min_net_bps: run.hit(i, ts, net, BAPatternConstants.EMPTY, period_ms, limit_ms)
        if not n: continue
        run.close()
        wins = sorted(run.windows, key=lambda x: -(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS]))[:10]
        out[BAFieldConstants.TRIANGLES].append(dict(path=BAPatternConstants.ARROW.join([names.get(t[0].from_asset, t[0].from_asset)] + [names.get(e.to_asset, e.to_asset) for e in t]), key=triangle_key(t), legs=[_leg(ms[e.market_id]) for e in t], samples=n, hits=run.hits,
                                     max_net_bps=round(best, 2), avg_net_bps=round(total / n, 2), first_seen=run.first, last_seen=run.last, available_s=sec(run.hits * period_ms), longest_s=sec(run.longest_ms),
                                     windows=[dict(start_ts=x[BAFieldConstants.START_TS], end_ts=x[BAFieldConstants.END_TS], max_net_bps=round(x[BAFieldConstants.MAX_NET_BPS], 2), duration_s=sec(x[BAFieldConstants.END_TS] - x[BAFieldConstants.START_TS] + period_ms)) for x in sorted(wins, key=lambda x: x[BAFieldConstants.START_TS])]))
    out[BAFieldConstants.TRIANGLES] = sorted(out[BAFieldConstants.TRIANGLES], key=lambda r: -r[BAFieldConstants.MAX_NET_BPS])[:settings.value(BASettingKeyConstants.TRI_MAX_ROWS)]
    return out
