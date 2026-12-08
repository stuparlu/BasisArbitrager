"""Live order book feed: one websocket connection per viewed market."""
import asyncio, logging, random, time

from ...repository import settings
from ...strings import T
from . import common

log = logging.getLogger("uvicorn.error")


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
            except common.Recycle: wait = 0; self.error = None; continue
            except Exception as e:
                self.state, self.error = "error", f"{type(e).__name__}: {e}"[:200]
                log.warning(T.log.feed.bookError, self.adapter.name, self.m["market_symbol"], self.error)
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
                raise ConnectionError(T.feeds.msg.connectionEnded)
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode("utf-8", "replace")
            if self.stream.feed(raw) and (top := self.stream.top(self.stream.depth)): self.snapshot = (top[0], top[1], common.now_ms())

    async def _ping(self, ws, msg, every):
        while True:
            await asyncio.sleep(every); await ws.send(msg)

    async def _age(self):
        await asyncio.sleep(self._s("max_age_s")); raise common.Recycle()

    def serve(self, depth):
        """The book with at most `depth` levels while it is live and fresh, else None (REST)."""
        s = self.snapshot
        if self.state != "live" or s is None or depth > self.stream.depth: return None
        if common.now_ms() - s[2] > settings.value("feed.stale_s") * 1000: return None
        return dict(kind="orderbook", bids=s[0][:depth], asks=s[1][:depth], ts=s[2], source="stream")
