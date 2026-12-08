"""Quote feed: one websocket connection carrying best bid/ask for many markets of one exchange."""
import asyncio, logging, random, time

from ...repository import settings
from ...strings import T
from . import common

log = logging.getLogger("uvicorn.error")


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
            except common.Recycle: wait = 0; self.error = None; continue                  # planned: a fresh connection before the venue's maximum age
            except Exception as e:
                self.state, self.error = "error", f"{type(e).__name__}: {e}"[:200]
                log.warning(T.log.feed.error, self.key, self.error)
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
            self.state, self.error, self.subscribed, self.opened_ms = "live", None, set(), common.now_ms()
            self.feeds.dirty = True
            self._wake.set()
            tasks = [asyncio.create_task(self._receive(ws)), asyncio.create_task(self._sync(ws))]
            if ping_msg: tasks.append(asyncio.create_task(self._ping(ws, ping_msg, ping_s)))
            if self._s("max_age_s"): tasks.append(asyncio.create_task(self._age()))
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done: t.result()                                        # re-raises the reason (closed, recycle, parse bug)
                raise ConnectionError(T.feeds.msg.connectionEnded)
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
            self.last_message_ms = ts = common.now_ms()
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
        await asyncio.sleep(self._s("max_age_s")); raise common.Recycle()

    def info(self):
        return dict(group=self.group, topics=len(self.desired), state=self.state, error=self.error, reconnects=self.reconnects, last_message_ms=self.last_message_ms)
