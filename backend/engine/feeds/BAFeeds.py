"""BAFeeds: the supervisor that plans and reconciles the quote and book connections on its own thread and event loop."""
import asyncio, logging, threading, time

from ...repository import BAExchangesRepository as exchanges_repo
from ...repository import BASettingsRepository as settings
from ...common.constants.BAFeedConstants import BAFeedConstants
from ...common.constants.BALogConstants import BALogConstants

from .. import exchanges as adapters
from ..notifier.BAWebSocketsNotifier import hub
from .BAFeedClock import now_ms
from .BARecycle import BARecycle
from .BABookConnection import BABookConnection
from .BAQuoteConnection import BAQuoteConnection
from .BALiveStore import BALiveStore
from ...common.constants.BASettingKeyConstants import BASettingKeyConstants
from ...common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAHttpConstants import BAHttpConstants
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals

log = logging.getLogger(BAEnvironmentConstants.LOGGER_UVICORN)
PLAN_EVERY_S = BAEngineLiterals.PLAN_EVERY_S                 # safety re-plan; writes through the API call resync() and are applied at once


def default_connector(url, **kw):
    """websockets with the CA bundle `requests` uses (certifi): the slim backend image has no system CA store, so the default context could not verify the exchanges."""
    import ssl
    import certifi
    from websockets.asyncio.client import connect
    return connect(url, ssl=ssl.create_default_context(cafile=certifi.where()) if url.startswith(BAHttpConstants.SCHEME_WSS) else None, **kw)



class BAFeeds:
    def __init__(self, connector=default_connector):
        self.connector, self.store, self.dirty = connector, BALiveStore(), False
        self.conns = {}                      # (exchange, group, chunk) -> BAQuoteConnection
        self._by_market = {}                 # market id -> BAQuoteConnection (replaced as a whole on every plan)
        self._books = {}                     # market id -> BABookConnection (live order books somebody watches)
        self._wanted = {}                    # market id -> (market, monotonic time of the last request): the viewers of live books
        self._refused = {}                   # market id -> when the last plan could not give it a stream (do not re-plan on every request)
        self._info = {}                      # exchange name -> {markets, capped, supported, enabled} from the last plan
        self._watched = []                   # the watched markets, given by the scheduler (the feeds never read the watchlist themselves)
        self._thread = self._loop = self._poke = None

    # ---- lifecycle (called by the collector: start/stop of the backend)
    def start(self):
        if self._thread and self._thread.is_alive(): return
        ready = threading.Event()
        def run():
            self._loop = asyncio.new_event_loop(); asyncio.set_event_loop(self._loop)
            self._poke = asyncio.Event(); ready.set()
            try: self._loop.run_until_complete(self._main())
            except asyncio.CancelledError: pass
            finally: self._loop.close()
        self._thread = threading.Thread(target=run, name=BAFieldConstants.FEEDS, daemon=True); self._thread.start(); ready.wait(3)

    def stop(self):
        loop, t = self._loop, self._thread
        if loop and t and t.is_alive():
            def cancel(): [task.cancel() for task in asyncio.all_tasks(loop)]
            try: loop.call_soon_threadsafe(cancel)
            except RuntimeError: pass
            t.join(timeout=BAEngineLiterals.PROCESS_JOIN_S)
        self._thread = None

    def set_watched(self, watched):
        """The scheduler hands over the watched markets every cycle and after every write. A changed list triggers a re-plan."""
        changed = [m[BAFieldConstants.ID] for m in watched] != [m[BAFieldConstants.ID] for m in self._watched]
        self._watched = list(watched)
        if changed: self.resync()

    def resync(self):
        """Re-plan now (after a write or a switch). Safe from any thread; nothing happens when the feeds were never started."""
        loop, poke = self._loop, self._poke
        if loop and poke:
            try: loop.call_soon_threadsafe(poke.set)
            except RuntimeError: pass

    # ---- what the rest of the backend reads
    def quote(self, mid):
        """The streamed quote of market `mid` ({bid, ask, price, bid_depth, ask_depth, ts}) while its connection is live and the value is fresh, else None (use REST)."""
        e, conn = self.store.get(mid), self._by_market.get(mid)
        if not e or not conn or conn.state != BAVocabularyConstants.TRANSPORT_LIVE: return None
        q, ts = e
        if now_ms() - ts > settings.value(BASettingKeyConstants.FEED_STALE_S) * 1000: return None
        return dict(q, ts=ts)

    def book(self, m, depth):
        """The streamed order book of market `m` ({kind, bids, asks, ts, source}) while its stream is live and fresh, else None (the caller uses REST). Every call counts
        as a viewer: the first one opens the stream (the supervisor re-plans at once), and it closes feed.book_idle_s after the last."""
        mid = m[BAFieldConstants.ID]; self._wanted[mid] = (m, time.monotonic()); bc = self._books.get(mid)
        if bc is None:
            if settings.value(BASettingKeyConstants.FEED_ENABLED) and time.monotonic() - self._refused.get(mid, -1e9) > PLAN_EVERY_S: self.resync()
            return None
        return bc.serve(depth)

    def status(self):
        """Per exchange: state (off | unsupported | idle | connecting | live | stale | error), markets planned / streaming now / over the cap, connections. Memory only."""
        out = {}
        for name, i in self._info.items():
            conns = [c for c in list(self.conns.values()) if c.key[0] == name]
            by_market = dict(self._by_market)
            fresh = sum(1 for m, c in by_market.items() if c.key[0] == name and self.quote(m))
            books = sum(1 for b in list(self._books.values()) if b.adapter.name == name and b.state == BAVocabularyConstants.TRANSPORT_LIVE)
            out[name] = dict(i, state=self._state(i, conns, fresh), streaming=fresh, books=books, connections=[c.info() for c in conns])
        return dict(enabled=settings.value(BASettingKeyConstants.FEED_ENABLED), exchanges=out)

    @staticmethod
    def _state(i, conns, fresh):
        if not i[BAFieldConstants.SUPPORTED]: return BAFieldConstants.UNSUPPORTED
        if not i[BAFieldConstants.ACTIVE]: return BAVocabularyConstants.OFF_WORD
        if not conns: return BAVocabularyConstants.STATE_IDLE
        live = [c for c in conns if c.state == BAVocabularyConstants.TRANSPORT_LIVE]
        if not live: return BAFieldConstants.ERROR if any(c.state == BAFieldConstants.ERROR for c in conns) else BAVocabularyConstants.STATE_CONNECTING
        return BAVocabularyConstants.TRANSPORT_LIVE if fresh else BAVocabularyConstants.STATE_STALE

    # ---- planning (blocking: runs in a worker thread)
    def _plan(self):
        """-> ({(exchange, group, chunk): {topic: [market ids]}}, info). Nothing streams unless the master switch and the collector are on."""
        info, plan = {}, {}
        on = settings.value(BASettingKeyConstants.FEED_ENABLED) and settings.value(BASettingKeyConstants.COLLECTOR_ENABLED)
        exs = exchanges_repo.list_all()
        watched = self._watched if on else []
        for e in exs:
            a = adapters.get(e.name)
            why = BAPatternConstants.EMPTY if not e.stream_enabled else BAFeedConstants.feeds.reason.masterOff if not settings.value(BASettingKeyConstants.FEED_ENABLED) else BAFeedConstants.feeds.reason.collectorOff if not settings.value(BASettingKeyConstants.COLLECTOR_ENABLED) else BAFeedConstants.feeds.reason.exchangeDisabled if not e.enabled else BAPatternConstants.EMPTY
            info[e.name] = dict(supported=bool(a and a.streamable), active=bool(on and e.enabled and e.stream_enabled), enabled=e.stream_enabled, markets=0, capped=0, reason=why)      # reason: why a switched-on exchange is not streaming
        for e in exs:
            i, a = info[e.name], adapters.get(e.name)
            if not i[BAFieldConstants.SUPPORTED] or not i[BAFieldConstants.ACTIVE]: continue
            try: cap, per = settings.value(BASettingKeyConstants.FEED_MAX_MARKETS.format(exchange=e.name)), settings.value(BASettingKeyConstants.FEED_MAX_STREAMS.format(exchange=e.name))
            except KeyError: i[BAFieldConstants.SUPPORTED] = False; continue                              # a streaming adapter without its feed.<name>.* settings
            mine = [m for m in watched if m[BAFieldConstants.EXCHANGE] == e.name and a.stream_group(m) is not None]          # watched_markets is ordered by market id
            i[BAFieldConstants.MARKETS], i[BAFieldConstants.CAPPED] = min(len(mine), cap), max(0, len(mine) - cap)
            groups = {}
            for m in mine[:cap]: groups.setdefault(a.stream_group(m), {}).setdefault(a.stream_topic(m), []).append(m[BAFieldConstants.ID])
            for g, topics in groups.items():
                names = sorted(topics)
                for n in range(0, len(names), per): plan[(e.name, g, n // per)] = {t: topics[t] for t in names[n:n + per]}
        return plan, info

    def _plan_books(self):
        """-> {market id: (market, adapter)} of the live books that may stream now (blocking: runs in a worker thread)."""
        now, idle = time.monotonic(), settings.value(BASettingKeyConstants.FEED_BOOK_IDLE_S)
        for mid, (m, t) in list(self._wanted.items()):
            if now - t > idle: self._wanted.pop(mid, None)
        want, refused, used = {}, {}, {}
        if not settings.value(BASettingKeyConstants.FEED_ENABLED): self._refused = {mid: now for mid in self._wanted}; return want
        exs = {e.name: e for e in exchanges_repo.list_all()}
        for mid, (m, t) in sorted(self._wanted.items()):
            name = m[BAFieldConstants.EXCHANGE]; e, a = exs.get(name), adapters.get(name)
            try: cap = settings.value(BASettingKeyConstants.FEED_MAX_BOOKS.format(exchange=name))
            except KeyError: cap = 0
            if not (e and a and e.enabled and e.stream_enabled and a.streamable and a.book_stream(m)) or used.get(name, 0) >= cap: refused[mid] = now; continue
            used[name] = used.get(name, 0) + 1; want[mid] = (m, a)
        self._refused = refused
        return want

    async def _reconcile(self):
        want = await asyncio.get_running_loop().run_in_executor(None, self._plan_books)
        for mid in [k for k in self._books if k not in want]: await self._books.pop(mid).stop()
        for mid, (m, a) in want.items():
            if mid not in self._books: self._books[mid] = bc = BABookConnection(self, m, a); bc.start()
        plan, info = await asyncio.get_running_loop().run_in_executor(None, self._plan)
        for key in [k for k in self.conns if k not in plan]: await self.conns.pop(key).stop()
        for key, desired in plan.items():
            c = self.conns.get(key)
            if c is None: c = self.conns[key] = BAQuoteConnection(self, key, adapters.get(key[0]), key[1]); c.start()
            gone = [m for t, ids in c.desired.items() if t not in desired for m in ids]
            if gone: self.store.drop(gone)
            c.set_desired(desired)
        self._by_market = {m: c for c in self.conns.values() for ids in c.desired.values() for m in ids}
        self._info = info                                   # published only now: a state "off" never shows connections that are still closing
        self.dirty = True                                   # the browsers get the new feed state (the notifier pushes it within 1/ws.push_hz s)

    async def _main(self):
        notifier = asyncio.create_task(self._notifier())
        try:
            while True:
                try: await self._reconcile()
                except asyncio.CancelledError: raise
                except Exception: log.exception(BALogConstants.log.feed.planFailed)
                try: await asyncio.wait_for(self._poke.wait(), PLAN_EVERY_S)
                except asyncio.TimeoutError: pass
                self._poke.clear()
        finally:
            notifier.cancel()
            for c in list(self.conns.values()) + list(self._books.values()): await c.stop()
            self.conns.clear(); self._books.clear(); self._by_market = {}; self.store.clear()

    async def _notifier(self):
        """At most ws.push_hz times a second: tell the browsers that streamed quotes changed (the hub recomputes only what is subscribed)."""
        while True:
            await asyncio.sleep(BAEngineLiterals.HUB_BURST_DIVISOR_S / max(1, settings.value(BASettingKeyConstants.WS_PUSH_HZ)))
            if self.dirty: self.dirty = False; hub.notify()


feeds = BAFeeds()
