"""Exchange websocket feeds: the venues PUSH best bid/ask to the backend instead of the collector fetching every market over REST each cycle.

Pieces:
  LiveStore   market id -> (quote, received at). Written by the feed connections, read by the collector (history snapshots) and the dashboard (live overlay).
  Conn        one websocket connection to one exchange (one per exchange + market group + chunk of `feed.<exchange>.max_streams` topics): connects, subscribes,
              keeps the subscriptions equal to what the plan wants (sends subscribe/unsubscribe diffs, no reconnect), parses, pings, reconnects with
              backoff, and opens a fresh connection before the venue's maximum connection age.
  Feeds       the supervisor, on its own thread with its own event loop (started and stopped by the collector, so backend/app.py needs no change).
              Every few seconds (and on `resync()` after a write) it computes the plan from the database and the settings and reconciles the Conns with it.

Live order books (Live market page) are separate: BookConn, one connection per viewed market, opened while somebody watches it (`Feeds.book`), closed
`feed.book_idle_s` after the last viewer, at most `feed.<exchange>.max_books` per exchange, only with `feed.enabled` and the exchange's own switch. Without a fresh
streamed book the caller fetches over REST.

A market streams only when ALL of these hold: setting feed.enabled, setting collector.enabled, the exchange is enabled and has stream_enabled, its adapter is
`streamable`, the market is on an enabled watchlist row, and it is within feed.<exchange>.max_markets. Everything else keeps using REST (the collector
decides per market and per cycle: a fresh stream value or `fetch`). Turning a switch off closes the connections without a restart.
Every limit of a venue is a setting (feed.<exchange>.*): nobody edits code when an exchange changes one."""
import asyncio, logging, random, threading, time

from ..repository import exchanges as exchanges_repo, quotes, settings
from . import exchanges as adapters
from .hub import hub

log = logging.getLogger("uvicorn.error")
PLAN_EVERY_S = 5.0                 # safety re-plan; writes through the API call resync() and are applied at once


def _now_ms(): return int(time.time() * 1000)


def _default_connector(url, **kw):
    """websockets with the CA bundle `requests` uses (certifi): the slim backend image has no system CA store, so the default context could not verify the exchanges."""
    import ssl
    import certifi
    from websockets.asyncio.client import connect
    return connect(url, ssl=ssl.create_default_context(cafile=certifi.where()) if url.startswith("wss:") else None, **kw)


class LiveStore:
    """Latest streamed quote per market id (thread-safe: the feed thread writes, the collector and request threads read)."""
    def __init__(self): self._d, self._lock = {}, threading.Lock()

    def put(self, mid, quote, ts):
        with self._lock: self._d[mid] = (quote, ts)

    def get(self, mid):
        with self._lock: return self._d.get(mid)

    def drop(self, mids):
        with self._lock:
            for m in mids: self._d.pop(m, None)

    def clear(self):
        with self._lock: self._d.clear()


class Conn:
    """One websocket connection and its subscriptions. All methods run on the feed thread's event loop."""
    def __init__(self, feeds, key, adapter, group):
        self.feeds, self.key, self.adapter, self.group = feeds, key, adapter, group
        self.desired = {}                   # topic -> [market ids]
        self.subscribed = set()
        self.state, self.error = "connecting", None
        self.reconnects, self.last_message_ms, self.opened_ms = 0, None, None
        self._wake, self._task, self._stop = asyncio.Event(), None, False

    def start(self): self._task = asyncio.get_running_loop().create_task(self._run())

    def set_desired(self, desired): self.desired = desired; self._wake.set()

    async def stop(self):
        self._stop = True
        if self._task:
            self._task.cancel(); await asyncio.gather(self._task, return_exceptions=True)
        self.feeds.store.drop([m for ids in self.desired.values() for m in ids])

    def _s(self, name): return settings.value(f"feed.{self.adapter.name}.{name}")

    async def _run(self):
        wait = None
        while not self._stop:
            began = time.time()
            try:
                await self._session()
            except asyncio.CancelledError: raise
            except _Recycle: wait = 0; self.error = None; continue                  # planned: a fresh connection before the venue's maximum age
            except Exception as e:
                self.state, self.error = "error", f"{type(e).__name__}: {e}"[:200]
                log.warning("feed %s: %s", self.key, self.error)
            self.state = "error" if self.error else "connecting"
            self.feeds.dirty = True
            if time.time() - began > 60: wait = None                               # it ran for a while: start the backoff over
            lo, hi = settings.value("feed.reconnect_min_s"), settings.value("feed.reconnect_max_s")
            wait = lo if wait is None else min(hi, max(lo, wait * 2))
            self.reconnects += 1
            await asyncio.sleep(wait * (0.8 + 0.4 * random.random()))
            self.state = "connecting"

    async def _session(self):
        ping_s, ping_msg = self._s("ping_s"), self.adapter.stream_ping()
        kw = dict(open_timeout=15, max_size=2 ** 20, ping_interval=None if ping_msg else ping_s, ping_timeout=ping_s)
        async with self.feeds.connector(self.adapter.stream_url(self.group), **kw) as ws:
            self.state, self.error, self.subscribed, self.opened_ms = "live", None, set(), _now_ms()
            self.feeds.dirty = True
            self._wake.set()
            tasks = [asyncio.create_task(self._receive(ws)), asyncio.create_task(self._sync(ws))]
            if ping_msg: tasks.append(asyncio.create_task(self._ping(ws, ping_msg, ping_s)))
            if self._s("max_age_s"): tasks.append(asyncio.create_task(self._age()))
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done: t.result()                                        # re-raises the reason (closed, recycle, parse bug)
                raise ConnectionError("connection ended")
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
            self.last_message_ms = ts = _now_ms()
            for topic, quote in self.adapter.stream_parse(raw):
                for mid in self.desired.get(topic, ()): self.feeds.store.put(mid, quote, ts)
                self.feeds.dirty = True

    async def _sync(self, ws):
        """Keep the venue's subscriptions equal to `desired`: send only the difference, in batches, paced by feed.<exchange>.pause_s."""
        while True:
            await self._wake.wait(); self._wake.clear()
            want = set(self.desired)
            for topics, on in ((want - self.subscribed, True), (self.subscribed - want, False)):
                for msg in self.adapter.stream_subscribe(topics, on) if topics else []:
                    await ws.send(msg); await asyncio.sleep(self._s("pause_s"))
                (self.subscribed.update if on else self.subscribed.difference_update)(topics)

    async def _ping(self, ws, msg, every):
        while True:
            await asyncio.sleep(every); await ws.send(msg)

    async def _age(self):
        await asyncio.sleep(self._s("max_age_s")); raise _Recycle()

    def info(self):
        return dict(group=self.group, topics=len(self.desired), state=self.state, error=self.error, reconnects=self.reconnects, last_message_ms=self.last_message_ms)


class BookConn:
    """One websocket connection carrying the live order book of one market. Same reconnect rules as Conn; the book lives in memory only."""
    def __init__(self, feeds, m, adapter):
        self.feeds, self.m, self.adapter = feeds, m, adapter
        self.stream = adapter.book_stream(m)
        self.snapshot = None                # (bids, asks, received ms)
        self.state, self.error, self.reconnects = "connecting", None, 0
        self._task, self._stop = None, False

    def start(self): self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self):
        self._stop = True
        if self._task:
            self._task.cancel(); await asyncio.gather(self._task, return_exceptions=True)

    def _s(self, name): return settings.value(f"feed.{self.adapter.name}.{name}")

    async def _run(self):
        wait = None
        while not self._stop:
            began = time.time()
            try: await self._session()
            except asyncio.CancelledError: raise
            except _Recycle: wait = 0; self.error = None; continue
            except Exception as e:
                self.state, self.error = "error", f"{type(e).__name__}: {e}"[:200]
                log.warning("book feed %s %s: %s", self.adapter.name, self.m["market_symbol"], self.error)
            self.snapshot = None
            if time.time() - began > 60: wait = None
            lo, hi = settings.value("feed.reconnect_min_s"), settings.value("feed.reconnect_max_s")
            wait = lo if wait is None else min(hi, max(lo, wait * 2))
            self.reconnects += 1
            await asyncio.sleep(wait * (0.8 + 0.4 * random.random()))
            self.state = "connecting"

    async def _session(self):
        self.stream = self.adapter.book_stream(self.m)                       # a new connection starts from an empty book
        ping_s, ping_msg = self._s("ping_s"), self.stream.ping()
        kw = dict(open_timeout=15, max_size=2 ** 20, ping_interval=None if ping_msg else ping_s, ping_timeout=ping_s)
        async with self.feeds.connector(self.stream.url, **kw) as ws:
            self.state, self.error = "live", None
            for msg in self.stream.subscribe(): await ws.send(msg)
            tasks = [asyncio.create_task(self._receive(ws))]
            if ping_msg: tasks.append(asyncio.create_task(self._ping(ws, ping_msg, ping_s)))
            if self._s("max_age_s"): tasks.append(asyncio.create_task(self._age()))
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done: t.result()
                raise ConnectionError("connection ended")
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
            if self.stream.feed(raw) and (top := self.stream.top(self.stream.depth)): self.snapshot = (top[0], top[1], _now_ms())

    async def _ping(self, ws, msg, every):
        while True:
            await asyncio.sleep(every); await ws.send(msg)

    async def _age(self):
        await asyncio.sleep(self._s("max_age_s")); raise _Recycle()

    def serve(self, depth):
        """The book with at most `depth` levels while it is live and fresh, else None (REST)."""
        s = self.snapshot
        if self.state != "live" or s is None or depth > self.stream.depth: return None
        if _now_ms() - s[2] > settings.value("feed.stale_s") * 1000: return None
        return dict(kind="orderbook", bids=s[0][:depth], asks=s[1][:depth], ts=s[2], source="stream")


class _Recycle(Exception): pass


class Feeds:
    def __init__(self, connector=_default_connector):
        self.connector, self.store, self.dirty = connector, LiveStore(), False
        self.conns = {}                      # (exchange, group, chunk) -> Conn
        self._by_market = {}                 # market id -> Conn (replaced as a whole on every plan)
        self._books = {}                     # market id -> BookConn (live order books somebody watches)
        self._wanted = {}                    # market id -> (market, monotonic time of the last request): the viewers of live books
        self._refused = {}                   # market id -> when the last plan could not give it a stream (do not re-plan on every request)
        self._info = {}                      # exchange name -> {markets, capped, supported, enabled} from the last plan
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
        self._thread = threading.Thread(target=run, name="feeds", daemon=True); self._thread.start(); ready.wait(3)

    def stop(self):
        loop, t = self._loop, self._thread
        if loop and t and t.is_alive():
            def cancel(): [task.cancel() for task in asyncio.all_tasks(loop)]
            try: loop.call_soon_threadsafe(cancel)
            except RuntimeError: pass
            t.join(timeout=3)
        self._thread = None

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
        if not e or not conn or conn.state != "live": return None
        q, ts = e
        if _now_ms() - ts > settings.value("feed.stale_s") * 1000: return None
        return dict(q, ts=ts)

    def book(self, m, depth):
        """The streamed order book of market `m` ({kind, bids, asks, ts, source}) while its stream is live and fresh, else None (the caller uses REST). Every call counts
        as a viewer: the first one opens the stream (the supervisor re-plans at once), and it closes feed.book_idle_s after the last."""
        mid = m["id"]; self._wanted[mid] = (m, time.monotonic()); bc = self._books.get(mid)
        if bc is None:
            if settings.value("feed.enabled") and time.monotonic() - self._refused.get(mid, -1e9) > PLAN_EVERY_S: self.resync()
            return None
        return bc.serve(depth)

    def status(self):
        """Per exchange: state (off | unsupported | idle | connecting | live | stale | error), markets planned / streaming now / over the cap, connections. Memory only."""
        out = {}
        for name, i in self._info.items():
            conns = [c for c in list(self.conns.values()) if c.key[0] == name]
            by_market = dict(self._by_market)
            fresh = sum(1 for m, c in by_market.items() if c.key[0] == name and self.quote(m))
            books = sum(1 for b in list(self._books.values()) if b.adapter.name == name and b.state == "live")
            out[name] = dict(i, state=self._state(i, conns, fresh), streaming=fresh, books=books, connections=[c.info() for c in conns])
        return dict(enabled=settings.value("feed.enabled"), exchanges=out)

    @staticmethod
    def _state(i, conns, fresh):
        if not i["supported"]: return "unsupported"
        if not i["active"]: return "off"
        if not conns: return "idle"
        live = [c for c in conns if c.state == "live"]
        if not live: return "error" if any(c.state == "error" for c in conns) else "connecting"
        return "live" if fresh else "stale"

    # ---- planning (blocking: runs in a worker thread)
    def _plan(self):
        """-> ({(exchange, group, chunk): {topic: [market ids]}}, info). Nothing streams unless the master switch and the collector are on."""
        info, plan = {}, {}
        on = settings.value("feed.enabled") and settings.value("collector.enabled")
        exs = exchanges_repo.list_all()
        watched = quotes.watched_markets() if on else []
        for e in exs:
            a = adapters.get(e.name)
            info[e.name] = dict(supported=bool(a and a.streamable), active=bool(on and e.enabled and e.stream_enabled), enabled=e.stream_enabled, markets=0, capped=0)
        for e in exs:
            i, a = info[e.name], adapters.get(e.name)
            if not i["supported"] or not i["active"]: continue
            try: cap, per = settings.value(f"feed.{e.name}.max_markets"), settings.value(f"feed.{e.name}.max_streams")
            except KeyError: i["supported"] = False; continue                              # a streaming adapter without its feed.<name>.* settings
            mine = [m for m in watched if m["exchange"] == e.name and a.stream_group(m) is not None]          # watched_markets is ordered by market id
            i["markets"], i["capped"] = min(len(mine), cap), max(0, len(mine) - cap)
            groups = {}
            for m in mine[:cap]: groups.setdefault(a.stream_group(m), {}).setdefault(a.stream_topic(m), []).append(m["id"])
            for g, topics in groups.items():
                names = sorted(topics)
                for n in range(0, len(names), per): plan[(e.name, g, n // per)] = {t: topics[t] for t in names[n:n + per]}
        return plan, info

    def _plan_books(self):
        """-> {market id: (market, adapter)} of the live books that may stream now (blocking: runs in a worker thread)."""
        now, idle = time.monotonic(), settings.value("feed.book_idle_s")
        for mid, (m, t) in list(self._wanted.items()):
            if now - t > idle: self._wanted.pop(mid, None)
        want, refused, used = {}, {}, {}
        if not settings.value("feed.enabled"): self._refused = {mid: now for mid in self._wanted}; return want
        exs = {e.name: e for e in exchanges_repo.list_all()}
        for mid, (m, t) in sorted(self._wanted.items()):
            name = m["exchange"]; e, a = exs.get(name), adapters.get(name)
            try: cap = settings.value(f"feed.{name}.max_books")
            except KeyError: cap = 0
            if not (e and a and e.enabled and e.stream_enabled and a.streamable and a.book_stream(m)) or used.get(name, 0) >= cap: refused[mid] = now; continue
            used[name] = used.get(name, 0) + 1; want[mid] = (m, a)
        self._refused = refused
        return want

    async def _reconcile(self):
        want = await asyncio.get_running_loop().run_in_executor(None, self._plan_books)
        for mid in [k for k in self._books if k not in want]: await self._books.pop(mid).stop()
        for mid, (m, a) in want.items():
            if mid not in self._books: self._books[mid] = bc = BookConn(self, m, a); bc.start()
        plan, info = await asyncio.get_running_loop().run_in_executor(None, self._plan)
        for key in [k for k in self.conns if k not in plan]: await self.conns.pop(key).stop()
        for key, desired in plan.items():
            c = self.conns.get(key)
            if c is None: c = self.conns[key] = Conn(self, key, adapters.get(key[0]), key[1]); c.start()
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
                except Exception: log.exception("feeds: plan failed")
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
            await asyncio.sleep(1 / max(1, settings.value("ws.push_hz")))
            if self.dirty: self.dirty = False; hub.notify()


feeds = Feeds()
