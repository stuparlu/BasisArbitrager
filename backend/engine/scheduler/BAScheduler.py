"""One collector cycle: decide how every watched market is served, spend each exchange's request budget on the stalest rows, fetch in parallel
runners and let every runner store what it fetched in ONE transaction.

 - stream  a fresh websocket value is stored as the snapshot (no request, no budget).
 - rest    the market is queued. Queue items: all due markets of a batch exchange (one call: BAExchange.fetch_many), or the due markets of one pair on
           another exchange (both legs of a pair are fetched together, so the gap is computed from quotes taken at the same time).
           Items are ordered by the age of their oldest quote; what does not fit the exchange's budget waits for the next cycle.
The BARegistry keeps one record per market (mode, last quote, error); BAFeeds gets the watched markets from here and only runs the connections."""
import time
from concurrent.futures import ThreadPoolExecutor

from ...repository import BAQuotesRepository as quotes
from ...repository import BASettingsRepository as settings
from ...common.constants.BAErrorsConstants import BAErrorsConstants

from .. import exchanges
from ..feeds import feeds
from ..graph import asset_key, board, market_edges
from .BALimiter import BALimiter
from ..opportunities.BAOpportunityLoader import load
from .BARegistry import BARegistry
from ...common.constants.BASettingKeyConstants import BASettingKeyConstants
from ...common.constants.BADatabaseConstants import BADatabaseConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.constants.BAPatternConstants import BAPatternConstants


class BAScheduler:
    def __init__(self):
        self.registry, self.limiter = BARegistry(), BALimiter()
        self.last = dict(due=0, queued=0, deferred=0)

    # ---- the watched markets: expanded from the opportunities, read once here, shared with the registry and the feeds
    def refresh(self):
        self.opportunities = load(enabled_only=True)
        by_id = {}
        for o in self.opportunities:
            for m in o.markets(): by_id.setdefault(m[BAFieldConstants.ID], m)
        watched = [by_id[i] for i in sorted(by_id)]                 # one fetch per market, however many opportunities use it
        self.registry.sync(watched); feeds.set_watched(watched)
        return watched

    def resync(self):
        """After a write through the API (or a switch): reload the watched markets and let the feeds re-plan. Safe from any thread."""
        try: self.refresh()
        except Exception: pass                                   # database not reachable: the next cycle tries again
        feeds.resync()

    def status(self):
        return dict(self.registry.status(), opportunities=len(getattr(self, BADatabaseConstants.TABLE_OPPORTUNITIES, [])), **self.last, venues=self.limiter.status())

    # ---- one cycle
    def run(self, t0):
        """-> dict(markets, streamed, queued, deferred). Results are in the registry (errors) and the database."""
        interval = settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S)
        watched = self.refresh(); ts = int(t0 * 1000); board.prune(m[BAFieldConstants.ID] for m in watched)
        streamed, due = [], []
        for m in watched:
            q = feeds.quote(m[BAFieldConstants.ID])
            if q: streamed.append((m, {k: v for k, v in q.items() if k != BAFieldConstants.TS}, None)); self.registry.mode(m[BAFieldConstants.ID], BAFieldConstants.STREAM)
            else: due.append(m); self.registry.mode(m[BAFieldConstants.ID], BAVocabularyConstants.TRANSPORT_REST)
        tasks, deferred, nofetcher = self._plan(due, interval)
        self._store(streamed + nofetcher, ts)
        workers = max(1, min(settings.value(BASettingKeyConstants.COLLECTOR_WORKERS), len(tasks)))
        if tasks:
            with ThreadPoolExecutor(max_workers=workers) as pool: list(pool.map(lambda t: self._run_task(t, ts), tasks))
        queued = sum(len(t[1]) for t in tasks)
        self.last = dict(due=len(due), queued=queued, deferred=deferred)
        return dict(markets=len(watched), streamed=len(streamed), queued=queued, deferred=deferred)

    def _plan(self, due, interval):
        """-> (tasks, deferred market count, results for markets without an adapter). A task is (exchange name, markets, is_batch)."""
        self.limiter.begin(interval)
        by_ex, items, nofetcher = {}, [], []
        for m in due: by_ex.setdefault(m[BAFieldConstants.EXCHANGE], []).append(m)
        for name, group in by_ex.items():
            a = exchanges.get(name)
            if not a: nofetcher += [(m, None, BAErrorsConstants.errors.pairs.noAdapter.fill(name=name)) for m in group]
            elif a.batch and len(group) > 1: items.append((self._oldest(group), name, group, True, 1))
            else:
                pairs = {}
                for m in group: pairs.setdefault(m[BAFieldConstants.PAIR_ID], []).append(m)
                items += [(self._oldest(ms), name, ms, False, len(ms) * a.calls_per_fetch) for ms in pairs.values()]
        items.sort(key=lambda i: i[0])                            # stalest first, so a cut-off budget never starves the same rows
        tasks, deferred = [], 0
        for _, name, ms, batch, cost in items:
            if self.limiter.take(name, cost): tasks.append((name, ms, batch))
            else: deferred += len(ms)
        return tasks, deferred, nofetcher

    def _oldest(self, ms): return min(self.registry.last(m[BAFieldConstants.ID]) for m in ms)

    def _run_task(self, task, ts):
        name, ms, batch = task
        a = exchanges.get(name)
        results = []
        try:
            with self.limiter.slot(name):
                if batch:
                    out = a.fetch_many(ms)
                    results = [(m, None, self._msg(out[m[BAFieldConstants.ID]])) if isinstance(out[m[BAFieldConstants.ID]], Exception) else (m, out[m[BAFieldConstants.ID]], None) for m in ms]
                else:
                    for m in ms:
                        try: results.append((m, a.fetch(m), None))
                        except Exception as e: results.append((m, None, self._msg(e)))
        except Exception as e: results = [(m, None, self._msg(e)) for m in ms]
        self._store(results, ts)

    @staticmethod
    def _msg(e): return f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"

    def _store(self, results, ts):
        """One transaction for everything this runner fetched; failures go to the registry."""
        good = []
        for m, q, err in results:
            if err: self.registry.fail(m[BAFieldConstants.ID], err)
            else: good.append((m, q))
        if not good: return
        try: lost = set(quotes.save_many([(m[BAFieldConstants.ID], q) for m, q in good], ts))
        except Exception as e:
            for m, _ in good: self.registry.fail(m[BAFieldConstants.ID], self._msg(e))
            return
        for m, q in good:
            if m[BAFieldConstants.ID] in lost: self.registry.fail(m[BAFieldConstants.ID], BAErrorsConstants.errors.books.marketGone)
            else: self.registry.ok(m[BAFieldConstants.ID], ts); self._board(m, q, ts)

    @staticmethod
    def _board(m, q, ts):
        """Put the market's fresh edges on the BAQuoteBoard. A DEX market trades its two tokens (token keys), any other market its pair's symbols."""
        try:
            if m.get(BAFieldConstants.BASE_ADDRESS): base, quote = asset_key(chain=m[BAFieldConstants.CHAIN], address=m[BAFieldConstants.BASE_ADDRESS]), asset_key(chain=m[BAFieldConstants.CHAIN], address=m[BAFieldConstants.QUOTE_ADDRESS])
            else: base, quote = asset_key(m[BAFieldConstants.BASE_SYMBOL]), asset_key(m[BAFieldConstants.QUOTE_SYMBOL])
            a = exchanges.get(m[BAFieldConstants.EXCHANGE])
            board.put(m[BAFieldConstants.EXCHANGE], m[BAFieldConstants.ID], market_edges(dict(m, **q), base, quote, fee_bps=m.get(BAFieldConstants.FEE_TAKER_BPS) or 0.0, gas_bps=a.gas_bps(m) if a else 0.0,
                                                          ts=ts, max_age_ms=(a.max_age_s(m) * 1000 or None) if a else None, source=BAFieldConstants.WS if feeds.quote(m[BAFieldConstants.ID]) else BAVocabularyConstants.TRANSPORT_REST))
        except Exception: pass                                     # the board is a convenience for detectors: it must never break a cycle


scheduler = BAScheduler()
