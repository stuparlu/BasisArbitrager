"""Gap maths: buy on exchange A at its ask, sell on exchange B at its bid, minus both taker fees."""
import time
from dataclasses import asdict

from ..engine import collector, feeds
from ..engine.graph import buy_edge, evaluate, market_edges, sell_edge
from ..repository.BAQuotesRepository import BAQuotesRepository as quotes
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..repository.BAUsersRepository import BAUsersRepository as users
from ..repository.BAWatchlistRepository import BAWatchlistRepository as watchlist
from .BACostsService import BACostsService as costs
from .BATriangularService import BATriangularService as triangular
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BANotFoundError
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def _edges(m, base=BAVocabularyConstants.ROLE_BASE, quote=BAVocabularyConstants.ROLE_QUOTE, now_ms=None):
    """The buy and sell edges of a market dict {bid, ask, price, depths, fee_taker_bps, gas_bps?, fetched_at?, max_age_s?}: the cross-venue gap is a 2-edge cycle
    on the shared evaluator (engine/graph), so it is the same arithmetic the triangular and DEX-cycle detectors use."""
    age = m.get(BAFieldConstants.MAX_AGE_S)
    return market_edges(m, base, quote, fee_bps=m[BAFieldConstants.FEE_TAKER_BPS], gas_bps=m.get(BAFieldConstants.GAS_BPS, 0.0), ts=m.get(BAFieldConstants.FETCHED_AT), max_age_ms=age * 1000 if age else None)


def route_net(a, b):
    """(gross_bps, net_bps) of buying on `a` and selling on `b`, or None when a price is missing. Each side needs ask/bid/price and fee_taker_bps (plus gas_bps,
    default 0, for a DEX market). Net = gross minus both sides' fee and gas in bps (the additive convention history and reports always used)."""
    buy = buy_edge(a, BAVocabularyConstants.ROLE_BASE, BAVocabularyConstants.ROLE_QUOTE, a[BAFieldConstants.FEE_TAKER_BPS], a.get(BAFieldConstants.GAS_BPS, 0.0)); sell = sell_edge(b, BAVocabularyConstants.ROLE_BASE, BAVocabularyConstants.ROLE_QUOTE, b[BAFieldConstants.FEE_TAKER_BPS], b.get(BAFieldConstants.GAS_BPS, 0.0))
    if not buy or not sell: return None
    r = evaluate((buy, sell))
    return r.gross_bps, r.net_bps


def _routes(markets, min_gap, assets=(BAVocabularyConstants.ROLE_BASE, BAVocabularyConstants.ROLE_QUOTE), now_ms=None):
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
            out.append(dict(buy=a[BAFieldConstants.LABEL], sell=b[BAFieldConstants.LABEL], gross_bps=round(r.gross_bps, 2), net_bps=round(r.net_bps, 2),
                            coins=None if r.executable_start is None else round(r.executable_start * buy.rate, 12), alert=r.net_bps >= min_gap))
    return sorted(out, key=lambda r: -r[BAFieldConstants.NET_BPS])


def _live(m):
    """A market whose exchange feed is live shows the streamed quote (as of its last message) instead of the one stored at the last collector cycle.
    `source` says which it is: ws = the live streamed value, rest = the value the collector fetched (also what a stream that went stale falls back to)."""
    q = feeds.quote(m[BAFieldConstants.ID])
    return dict(m, source=BAFieldConstants.WS, bid=q[BAFieldConstants.BID], ask=q[BAFieldConstants.ASK], price=q[BAFieldConstants.PRICE], bid_depth=q[BAFieldConstants.BID_DEPTH], ask_depth=q[BAFieldConstants.ASK_DEPTH], fetched_at=q[BAFieldConstants.TS]) if q else dict(m, source=BAVocabularyConstants.TRANSPORT_REST)


def watch_view(user_id):
    """The user's watchlist rows with each watched market's latest quote and the buy/sell routes ranked by net gap."""
    out = []
    for w in watchlist.list_all(user_id):
        ms = [dict(id=m[BAFieldConstants.ID], label=f"{m[BAFieldConstants.EXCHANGE]}{BAPatternConstants.SPACE}{m[BAFieldConstants.MARKET_TYPE]}", exchange=m[BAFieldConstants.EXCHANGE], market_type=m[BAFieldConstants.MARKET_TYPE], market_symbol=m[BAFieldConstants.MARKET_SYMBOL], fee_taker_bps=m[BAFieldConstants.FEE_TAKER_BPS],
                   bid=m[BAFieldConstants.BID], ask=m[BAFieldConstants.ASK], price=m[BAFieldConstants.PRICE], bid_depth=m[BAFieldConstants.BID_DEPTH], ask_depth=m[BAFieldConstants.ASK_DEPTH], fetched_at=m[BAFieldConstants.FETCHED_AT], source=m[BAFieldConstants.SOURCE],
                   route=m[BAFieldConstants.ROUTE], impact_bps=m[BAFieldConstants.IMPACT_BPS], gas_bps=costs.gas_bps(m), max_age_s=costs.max_age_s(m))      # route / impact: what a DEX quote says about itself; gas: folded into the net gap
              for m in map(_live, quotes.markets_with_quotes(w.pair_id)) if m[BAFieldConstants.EXCHANGE_ID] in w.exchange_ids]
        now = int(time.time() * 1000)
        for m in ms: m[BAVocabularyConstants.STATE_STALE] = bool(m[BAFieldConstants.FETCHED_AT] and m[BAFieldConstants.MAX_AGE_S] and now - m[BAFieldConstants.FETCHED_AT] > m[BAFieldConstants.MAX_AGE_S] * 1000)        # shown, but not used for gaps or alerts
        base, _, quote = w.pair.partition(BAPatternConstants.SLASH)
        routes = _routes([m for m in ms if m[BAFieldConstants.FETCHED_AT] and not m[BAVocabularyConstants.STATE_STALE]], w.min_gap_bps, (base, quote), now)
        out.append(asdict(w) | {BAFieldConstants.MARKETS: ms, BAFieldConstants.ROUTES: routes, BAFieldConstants.BEST: routes[0] if routes else None})
    return out


def dashboard(user_id):
    if not users.get(user_id): raise BANotFoundError(BAErrorsConstants.errors.dashboard.userNotFound, user_id=user_id)
    return {BAFieldConstants.STATE: collector.snapshot(), BAFieldConstants.WATCHES: watch_view(user_id), BAFieldConstants.TRIANGLES: triangular.view(user_id)}
