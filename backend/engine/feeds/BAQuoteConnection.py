"""Quote feed: one websocket connection carrying best bid/ask for many markets of one exchange."""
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


class BAQuoteConnection:
    """One websocket connection and its subscriptions. All methods run on the feed thread's event loop."""
    def __init__(self, feeds, key, adapter, group):
        self.feeds, self.key, self.adapter, self.group = feeds, key, adapter, group
        self.desired = {}                   # topic -> [market ids]
        self.subscribed = set()
        self.state, self.error = BAVocabularyConstants.STATE_CONNECTING, None
        self.reconnects, self.last_message_ms, self.opened_ms = 0, None, None
        self._wake, self._task, self._stop = asyncio.Event(), None, False

    def start(self): self._task = asyncio.get_running_loop().create_task(self._run())

    def set_desired(self, desired): self.desired = desired; self._wake.set()

    async def stop(self):
        self._stop = True
        if self._task:
            self._task.cancel(); await asyncio.gather(self._task, return_exceptions=True)
        self.feeds.store.drop([m for ids in self.desired.values() for m in ids])

    def _s(self, key): return settings.value(key.format(exchange=self.adapter.name))

    async def _run(self):
        wait = None
        while not self._stop:
            began = time.time()
            try:
                await self._session()
            except asyncio.CancelledError: raise
            except common.BARecycle: wait = 0; self.error = None; continue                  # planned: a fresh connection before the venue's maximum age
            except Exception as e:
                self.state, self.error = BAFieldConstants.ERROR, f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"[:200]
                log.warning(BALogConstants.log.feed.error, self.key, self.error)
            self.state = BAFieldConstants.ERROR if self.error else BAVocabularyConstants.STATE_CONNECTING
            self.feeds.dirty = True
            if time.time() - began > 60: wait = None                               # it ran for a while: start the backoff over
            lo, hi = settings.value(BASettingKeyConstants.FEED_RECONNECT_MIN_S), settings.value(BASettingKeyConstants.FEED_RECONNECT_MAX_S)
            wait = lo if wait is None else min(hi, max(lo, wait * 2))
            self.reconnects += 1
            await asyncio.sleep(wait * (BAEngineLiterals.BACKOFF_JITTER_MIN + BAEngineLiterals.BACKOFF_JITTER_SPAN * random.random()))
            self.state = BAVocabularyConstants.STATE_CONNECTING

    async def _session(self):
        ping_s, ping_msg = self._s(BASettingKeyConstants.FEED_PING_S), self.adapter.stream_ping()
        kw = dict(open_timeout=BAEngineLiterals.SOCKET_OPEN_TIMEOUT_S, max_size=BAEngineLiterals.SOCKET_MAX_MESSAGE_BYTES, ping_interval=None if ping_msg else ping_s, ping_timeout=ping_s)
        async with self.feeds.connector(self.adapter.stream_url(self.group), **kw) as ws:
            self.state, self.error, self.subscribed, self.opened_ms = BAVocabularyConstants.TRANSPORT_LIVE, None, set(), now_ms()
            self.feeds.dirty = True
            self._wake.set()
            tasks = [asyncio.create_task(self._receive(ws)), asyncio.create_task(self._sync(ws))]
            if ping_msg: tasks.append(asyncio.create_task(self._ping(ws, ping_msg, ping_s)))
            if self._s(BASettingKeyConstants.FEED_MAX_AGE_S): tasks.append(asyncio.create_task(self._age()))
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for t in done: t.result()                                        # re-raises the reason (closed, recycle, parse bug)
                raise ConnectionError(BAFeedConstants.feeds.msg.connectionEnded)
            finally:
                for t in tasks: t.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    async def _receive(self, ws):
        async for raw in ws:
            if isinstance(raw, bytes): raw = raw.decode(BAHttpConstants.CHARSET_UTF8, BAFieldConstants.REPLACE)
            self.last_message_ms = ts = now_ms()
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
                    await ws.send(msg); await asyncio.sleep(self._s(BASettingKeyConstants.FEED_PAUSE_S))
                (self.subscribed.update if on else self.subscribed.difference_update)(topics)

    async def _ping(self, ws, msg, every):
        while True:
            await asyncio.sleep(every); await ws.send(msg)

    async def _age(self):
        await asyncio.sleep(self._s(BASettingKeyConstants.FEED_MAX_AGE_S)); raise common.BARecycle()

    def info(self):
        return dict(group=self.group, topics=len(self.desired), state=self.state, error=self.error, reconnects=self.reconnects, last_message_ms=self.last_message_ms)
