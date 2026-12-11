"""One collector cycle: decide how every watched market is served, spend each exchange's request budget on the stalest rows, fetch in parallel
runners and let every runner store what it fetched in ONE transaction. Quotes arrive only over REST (the engine has no venue websocket path).

 - rest    the market is queued. Queue items: all due markets of a batch exchange (one call: BAExchange.fetch_many), or the due markets of one pair on
           another exchange (both legs of a pair are fetched together, so the gap is computed from quotes taken at the same time).
           Items are ordered by the age of their oldest quote; what does not fit the exchange's budget waits for the next cycle.
The memory store keeps one record per market (last quote, error) and the cycle's opportunities."""
import time
from concurrent.futures import ThreadPoolExecutor

from ....repository import BAQuotesRepository as quotes
from ....repository import BASettingsRepository as settings
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ... import exchange
from ..evaluation import asset_key, market_edges
from ...memory import memory
from .BAMonitoringRestRateLimiter import BAMonitoringRestRateLimiter
from ...opportunity.BAOpportunityLoader import load
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BALogConstants import BALogConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name


class BAMonitoringScheduler:
    def __init__(self):
        self.limiter = BAMonitoringRestRateLimiter()
        self.last = dict(due=0, queued=0, deferred=0)

    # ---- the watched markets: expanded from the opportunities, read once here, shared with the memory store
    def refresh(self):
        memory.set_opportunities(load(enabled_only=True))
        by_id = {}
        for o in memory.opportunities():
            for m in o.markets(): by_id.setdefault(m[BAFieldConstants.ID], m)
        watched = [by_id[i] for i in sorted(by_id)]                 # one fetch per market, however many opportunities use it
        memory.sync_markets(watched, keep=set(memory.wanted_books(int(time.time() * 1000)).keys()))     # a live book may be of an unwatched market
        return watched

    def resync(self):
        """After a write through the API (or a switch): reload the watched markets. Safe from any thread."""
        try: self.refresh()
        except Exception as e: log.warning(BALogConstants.log.collector.resyncFailed, error=e)   # next cycle tries again

    def status(self):
        return dict(**memory.status(int(time.time() * 1000), settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S) * 1000), **self.last, venues=self.limiter.status())

    # ---- one cycle
    def run(self, t0):
        """-> dict(markets, queued, deferred). Results are in the memory store (errors) and the database."""
        interval = settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S)
        watched = self.refresh(); ts = int(t0 * 1000); memory.board.prune(m[BAFieldConstants.ID] for m in watched); memory.keep_books(set(m[BAFieldConstants.ID] for m in watched) | set(memory.wanted_books(ts).keys()))
        tasks, deferred, nofetcher = self._plan(watched, interval)
        self._store(nofetcher, ts)
        workers = max(1, min(settings.value(BASettingKeyConstants.COLLECTOR_WORKERS), len(tasks)))
        if tasks:
            with ThreadPoolExecutor(max_workers=workers) as pool: list(pool.map(lambda t: self._run_task(t, ts), tasks))
        queued = sum(len(t[1]) for t in tasks)
        self.last = dict(due=len(watched), queued=queued, deferred=deferred)
        log.debug(BALogConstants.log.collector.cycle, len(watched), queued, deferred)
        return dict(markets=len(watched), queued=queued, deferred=deferred)

    def _plan(self, due, interval):
        """-> (tasks, deferred market count, results for markets without an adapter). A task is (exchange name, markets, is_batch, book depth or None)."""
        self.limiter.begin(interval)
        by_ex, items, nofetcher = {}, [], []
        for m in due: by_ex.setdefault(m[BAFieldConstants.EXCHANGE], []).append(m)
        for name, group in by_ex.items():
            a = exchange.get(name)
            if not a: nofetcher += [(m, None, BAErrorsConstants.errors.pairs.noAdapter.fill(name=name)) for m in group]
            elif a.batch and len(group) > 1: items.append((self._oldest(group), name, group, True, 1, None))
            else:
                pairs = {}
                for m in group: pairs.setdefault(m[BAFieldConstants.PAIR_ID], []).append(m)
                items += [(self._oldest(ms), name, ms, False, len(ms) * a.calls_per_fetch, None) for ms in pairs.values()]
        items += self._book_items(due, interval)                  # the live books somebody is looking at: one item per market
        items.sort(key=lambda i: i[0])                            # stalest first, so a cut-off budget never starves the same rows
        tasks, deferred = [], 0
        for _, name, ms, batch, cost, depth in items:
            if self.limiter.take(name, cost): tasks.append((name, ms, batch, depth))
            else: deferred += len(ms)
        return tasks, deferred, nofetcher

    @staticmethod
    def _book_items(due, interval):
        """Book items: one per market in demand whose stored book is older than one cycle (a DEX has no ladder). Age 0 = never fetched,
        so it is first in line."""
        now = int(time.time() * 1000)
        by_id = {m[BAFieldConstants.ID]: m for m in due}
        out = []
        for mid, depth in memory.wanted_books(now).items():
            m = by_id.get(mid) or quotes.get_market(mid)                      # a live book may be wanted for a market nobody watches
            if not m or m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.DEX or not exchange.get(m[BAFieldConstants.EXCHANGE]): continue
            ts = memory.book_ts(mid)
            if ts and now - ts < interval * 1000: continue
            out.append((ts or 0, m[BAFieldConstants.EXCHANGE], [m], False, 1, depth))
        return out

    def _oldest(self, ms): return min(memory.last_quote_ms(m[BAFieldConstants.ID]) for m in ms)

    def _run_task(self, task, ts):
        name, ms, batch, depth = task
        a = exchange.get(name)
        if depth: return self._run_book(ms[0], depth, a)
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

    def _run_book(self, m, depth, a):
        """One live book of one market, through the venue adapter, inside the exchange's request budget."""
        try:
            with self.limiter.slot(m[BAFieldConstants.EXCHANGE]):
                b = dict(a.book(m, depth), **{BAFieldConstants.TS: int(time.time() * 1000)})
            memory.put_book(m[BAFieldConstants.ID], b); memory.book_ok(m[BAFieldConstants.ID], b[BAFieldConstants.TS])
        except Exception as e: memory.fail(m[BAFieldConstants.ID], self._msg(e))

    @staticmethod
    def _msg(e): return f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"

    def _store(self, results, ts):
        """One transaction for everything this runner fetched; failures go to the memory store."""
        good = []
        for m, q, err in results:
            if err:
                memory.fail(m[BAFieldConstants.ID], err)
                log.warning(BALogConstants.log.collector.fetchFailed, m[BAFieldConstants.EXCHANGE], m.get(BAFieldConstants.MARKET_SYMBOL) or m[BAFieldConstants.ID], err)
            else: good.append((m, q))
        if not good: return
        try: lost = set(quotes.save_many([(m[BAFieldConstants.ID], q) for m, q in good], ts))
        except Exception as e:
            for m, _ in good: memory.fail(m[BAFieldConstants.ID], self._msg(e))
            log.error(BALogConstants.log.collector.storeFailed, len(good), self._msg(e), error=e)
            return
        for m, q in good:
            if m[BAFieldConstants.ID] in lost: memory.fail(m[BAFieldConstants.ID], BAErrorsConstants.errors.books.marketGone)
            else: memory.quote_ok(m[BAFieldConstants.ID], ts); self._board(m, q, ts)

    @staticmethod
    def _board(m, q, ts):
        """Put the market's fresh edges on the BAEvaluationBoard. A DEX market trades its two tokens (token keys), any other market its pair's symbols."""
        try:
            if m.get(BAFieldConstants.BASE_ADDRESS): base, quote = asset_key(chain=m[BAFieldConstants.CHAIN], address=m[BAFieldConstants.BASE_ADDRESS]), asset_key(chain=m[BAFieldConstants.CHAIN], address=m[BAFieldConstants.QUOTE_ADDRESS])
            else: base, quote = asset_key(m[BAFieldConstants.BASE_SYMBOL]), asset_key(m[BAFieldConstants.QUOTE_SYMBOL])
            a = exchange.get(m[BAFieldConstants.EXCHANGE])
            memory.put_edges(m[BAFieldConstants.EXCHANGE], m[BAFieldConstants.ID], market_edges(dict(m, **q), base, quote, fee_bps=m.get(BAFieldConstants.FEE_TAKER_BPS) or 0.0, gas_bps=a.gas_bps(m) if a else 0.0,
                                                          ts=ts, max_age_ms=(a.max_age_s(m) * 1000 or None) if a else None, source=BAVocabularyConstants.TRANSPORT_REST))
        except Exception: pass                                     # the board is a convenience for detectors: it must never break a cycle


scheduler = BAMonitoringScheduler()
