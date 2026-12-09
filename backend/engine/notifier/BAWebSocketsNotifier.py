"""Websockets notifier: the browsers connected to /api/ws, what each of them subscribed to, and the fan-out of messages to them.
Pure mechanism, no business rules and no imports from the service layer: the service layer registers a provider per topic
(`hub.provide(topic, fn)`), the controller registers clients, the collector and the services only call `notify()` / `changed()`.

Threading: the hub lives on the event loop of the first connected client (the app's loop). `notify`, `changed`, `drop_*` may be called from any
thread (collector thread, request threads) and do nothing when nobody is connected. Providers are blocking functions and always run in a worker thread.

Delivery: every client holds ONE slot per subscription key (the newest message replaces an unsent older one), so a slow browser never builds a queue:
it receives the latest state, not every tick."""
import asyncio, logging
from starlette.concurrency import run_in_threadpool

from ...repository import BASettingsRepository as settings
from ...common.constants.BALogConstants import BALogConstants
from ...common.constants.BAWebSocketConstants import BAWebSocketConstants
from ...common.constants.BASettingKeyConstants import BASettingKeyConstants
from ...common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals

log = logging.getLogger(BAEnvironmentConstants.LOGGER_UVICORN)


class BAWebSocketsNotifier:
    def __init__(self):
        self.loop = None
        self.clients = set()
        self.providers = {}                    # topic -> blocking function(params) -> message (book: (message, wait_seconds))
        self._refreshing = self._again = False
        self._books = {}                       # key -> {"task", "last"}: ONE upstream loop per live book, shared by every subscribed tab

    def provide(self, topic, fn): self.providers[topic] = fn

    # ---- clients (event loop only)
    def register(self, client):
        if self.loop is None or self.loop.is_closed(): self.loop = asyncio.get_running_loop()
        self.clients.add(client)

    def unregister(self, client):
        self.clients.discard(client)
        for key in list(client.subs): self._drop_sub(client, key)
        if not self.clients: self.loop = None

    async def subscribe(self, client, topic, params, key):
        """Add (or repeat) a subscription and answer with the full current state of the topic."""
        client.subs[key] = (topic, params)
        if topic == BAFieldConstants.CHANGED: return
        if topic == BAFieldConstants.BOOK: self._join_book(client, key, params); return
        try: client.put(key, await run_in_threadpool(self.providers[topic], params))
        except Exception as e: client.put(key, {BAFieldConstants.OP: BAFieldConstants.ERROR, BAFieldConstants.TOPIC: topic, BAFieldConstants.MESSAGE: f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"})

    def unsubscribe(self, client, key):
        if key in client.subs: self._drop_sub(client, key)

    def _drop_sub(self, client, key):
        topic, _ = client.subs.pop(key, (None, None))
        if topic == BAFieldConstants.BOOK and not any(key in c.subs for c in self.clients) and (b := self._books.pop(key, None)): b[BAFieldConstants.TASK].cancel()

    # ---- live books: one shared loop per (market, depth) while somebody watches it
    def _join_book(self, client, key, params):
        b = self._books.get(key)
        if b is None:
            nb: dict = {BAFieldConstants.TASK: None, BAFieldConstants.LAST: None}; self._books[key] = nb; nb[BAFieldConstants.TASK] = asyncio.get_running_loop().create_task(self._book_loop(key, params, nb))
        elif b[BAFieldConstants.LAST] is not None: client.put(key, b[BAFieldConstants.LAST])

    async def _book_loop(self, key, params, b):
        while True:
            try: msg, wait = await run_in_threadpool(self.providers[BAFieldConstants.BOOK], params)
            except Exception as e: msg, wait = {BAFieldConstants.OP: BAFieldConstants.BOOK, BAFieldConstants.MARKET_ID: params[BAFieldConstants.MARKET_ID], BAFieldConstants.DEPTH: params[BAFieldConstants.DEPTH], BAFieldConstants.ERROR: f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"}, 5
            if b[BAFieldConstants.LAST] is None or msg.get(BAFieldConstants.ERROR) or msg.get(BAFieldConstants.TS) != b[BAFieldConstants.LAST].get(BAFieldConstants.TS):
                b[BAFieldConstants.LAST] = msg
                for c in list(self.clients):
                    if key in c.subs: c.put(key, msg)
            await asyncio.sleep(max(BAEngineLiterals.HUB_BOOK_MIN_WAIT_S, wait))

    # ---- push after a change (any thread)
    def _call(self, fn, *args):
        loop = self.loop
        if loop is None: return
        try: loop.call_soon_threadsafe(fn, *args)
        except RuntimeError: self.loop = None            # that loop is gone (shutdown, tests)

    def notify(self):
        """Something the dashboard/state show may have changed (collector cycle done, a write): resend those topics to everyone subscribed."""
        self._call(self._request_refresh)

    def changed(self, what):
        """A write happened in `what` (users, pairs, watchlist, ...): tell the open tabs to reload it, and refresh the pushed topics."""
        self._call(self._announce, what)

    def drop_user(self, user_id, keep_session=None):
        self._call(self._drop, lambda c: c.user.id == user_id and c.session_id != keep_session, 4401, BAWebSocketConstants.ws.close.sessionEnded)

    def drop_session(self, session_id):
        self._call(self._drop, lambda c: c.session_id == session_id, 4401, BAWebSocketConstants.ws.close.loggedOut)

    def _drop(self, match, code, reason):
        for c in list(self.clients):
            if match(c): c.close(code, reason)

    def _announce(self, what):
        for c in self.clients:
            if BAFieldConstants.CHANGED in c.subs: c.put(f"{BAVocabularyConstants.SUBSCRIPTION_CHANGED}{what}", {BAFieldConstants.OP: BAFieldConstants.CHANGED, BAFieldConstants.WHAT: what})
        self._request_refresh()

    def _request_refresh(self):
        if self._refreshing: self._again = True; return          # one recompute at a time; a burst of writes costs one more pass
        self._refreshing = True; asyncio.get_running_loop().create_task(self._refresh())

    async def _refresh(self):
        try:
            while True:
                self._again = False
                wanted = {}                                             # key -> (topic, params): every distinct pushed subscription is computed once
                for c in self.clients:
                    for key, (topic, params) in c.subs.items():
                        if topic in (BAFieldConstants.DASHBOARD, BAFieldConstants.STATE): wanted[key] = (topic, params)
                for key, (topic, params) in wanted.items():
                    try: msg = await run_in_threadpool(self.providers[topic], params)
                    except Exception as e: msg = {BAFieldConstants.OP: BAFieldConstants.ERROR, BAFieldConstants.TOPIC: topic, BAFieldConstants.MESSAGE: f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"}
                    for c in list(self.clients):
                        if key in c.subs: c.put(key, msg)
                if not self._again: return
                await asyncio.sleep(BAEngineLiterals.HUB_BURST_DIVISOR_S / max(1, settings.value(BASettingKeyConstants.WS_PUSH_HZ)))          # a burst of changes costs at most ws.push_hz passes a second
        except Exception: log.exception(BALogConstants.log.hub.refreshFailed)
        finally: self._refreshing = False


hub = BAWebSocketsNotifier()
