"""Live order book feed: one websocket connection per viewed market."""
import asyncio, logging, random, time

from ...repository import BASettingsRepository as settings
from ...common.constants.BAFeedConstants import BAFeedConstants
from ...common.constants.BALogConstants import BALogConstants

from .BAFeedClock import now_ms
from .BARecycle import BARecycle
from ...common.constants.BASettingKeyConstants import BASettingKeyConstants
from ...common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAHttpConstants import BAHttpConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals
from ...common.constants.BAPatternConstants import BAPatternConstants

log = logging.getLogger(BAEnvironmentConstants.LOGGER_UVICORN)


class BABookConnection:
    """One websocket connection carrying the live order book of one market. Same reconnect rules as BAQuoteConnection; the book lives in memory only."""
    def __init__(self, feeds, m, adapter):
        self.feeds, self.m, self.adapter = feeds, m, adapter
        self.stream = adapter.book_stream(m)
        self.snapshot = None                # (bids, asks, received ms)
        self.state, self.error, self.reconnects = BAVocabularyConstants.STATE_CONNECTING, None, 0
        self._task, self._stop = None, False

    def start(self): self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self):
        self._stop = True
        if self._task:
            self._task.cancel(); await asyncio.gather(self._task, return_exceptions=True)

    def _s(self, key): return settings.value(key.format(exchange=self.adapter.name))

    async def _run(self):
        wait = None
        while not self._stop:
            began = time.time()
            try: await self._session()
            except asyncio.CancelledError: raise
            except common.BARecycle: wait = 0; self.error = None; continue
            except Exception as e:
                self.state, self.error = BAFieldConstants.ERROR, f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"[:200]
                log.warning(BALogConstants.log.feed.bookError, self.adapter.name, self.m[BAFieldConstants.MARKET_SYMBOL], self.error)
            self.snapshot = None
            if time.time() - began > 60: wait = None
            lo, hi = settings.value(BASettingKeyConstants.FEED_RECONNECT_MIN_S), settings.value(BASettingKeyConstants.FEED_RECONNECT_MAX_S)
            wait = lo if wait is None else min(hi, max(lo, wait * 2))
            self.reconnects += 1
            await asyncio.sleep(wait * (BAEngineLiterals.BACKOFF_JITTER_MIN + BAEngineLiterals.BACKOFF_JITTER_SPAN * random.random()))
            self.state = BAVocabularyConstants.STATE_CONNECTING

    async def _session(self):
        self.stream = self.adapter.book_stream(self.m)                       # a new connection starts from an empty book
        ping_s, ping_msg = self._s(BASettingKeyConstants.FEED_PING_S), self.stream.ping()
        kw = dict(open_timeout=BAEngineLiterals.SOCKET_OPEN_TIMEOUT_S, max_size=BAEngineLiterals.SOCKET_MAX_MESSAGE_BYTES, ping_interval=None if ping_msg else ping_s, ping_timeout=ping_s)
        async with self.feeds.connector(self.stream.url, **kw) as ws:
            self.state, self.error = BAVocabularyConstants.TRANSPORT_LIVE, None
            for msg in self.stream.subscribe(): await ws.send(msg)
            tasks = [asyncio.create_task(self._receive(ws))]
            if ping_msg: tasks.append(asyncio.create_task(self._ping(ws, ping_msg, ping_s)))
            if self._s(BASettingKeyConstants.FEED_MAX_AGE_S): tasks.append(asyncio.create_task(self._age()))
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done: t.result()
                raise ConnectionError(BAFeedConstants.feeds.msg.connectionEnded)
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode(BAHttpConstants.CHARSET_UTF8, BAFieldConstants.REPLACE)
            if self.stream.feed(raw) and (top := self.stream.top(self.stream.depth)): self.snapshot = (top[0], top[1], now_ms())

    async def _ping(self, ws, msg, every):
        while True:
            await asyncio.sleep(every); await ws.send(msg)

    async def _age(self):
        await asyncio.sleep(self._s(BASettingKeyConstants.FEED_MAX_AGE_S)); raise common.BARecycle()

    def serve(self, depth):
        """The book with at most `depth` levels while it is live and fresh, else None (REST)."""
        s = self.snapshot
        if self.state != BAVocabularyConstants.TRANSPORT_LIVE or s is None or depth > self.stream.depth: return None
        if now_ms() - s[2] > settings.value(BASettingKeyConstants.FEED_STALE_S) * 1000: return None
        return dict(kind=BAFieldConstants.ORDERBOOK, bids=s[0][:depth], asks=s[1][:depth], ts=s[2], source=BAFieldConstants.STREAM)
