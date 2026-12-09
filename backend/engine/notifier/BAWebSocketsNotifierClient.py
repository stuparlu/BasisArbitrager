"""One browser tab connected to /api/ws: what it subscribed to, one outbox slot per key, and the close request.
Pure mechanism, no business rules and no imports from the service layer: the service layer registers a provider per topic
(`hub.provide(topic, fn)`), the controller registers clients, the collector and the services only call `notify()` / `changed()`.

Threading: the hub lives on the event loop of the first connected client (the app's loop). `notify`, `changed`, `drop_*` may be called from any
thread (collector thread, request threads) and do nothing when nobody is connected. Providers are blocking functions and always run in a worker thread.

Delivery: every client holds ONE slot per subscription key (the newest message replaces an unsent older one), so a slow browser never builds a queue:
it receives the latest state, not every tick."""
import asyncio, logging

from ...common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals

log = logging.getLogger(BAEnvironmentConstants.LOGGER_UVICORN)


class BAWebSocketsNotifierClient:
    """One connected browser tab."""
    def __init__(self, user, session_id):
        self.user, self.session_id = user, session_id
        self.subs = {}                 # key -> (topic, params)
        self._out = {}                 # key -> latest unsent message (insertion ordered)
        self._wake = asyncio.Event()
        self.close_code = None         # set when the server wants this connection closed (code, reason)
        self.close_reason = BAPatternConstants.EMPTY

    def put(self, key, msg):
        self._out.pop(key, None); self._out[key] = msg; self._wake.set()

    def error(self, msg):
        """Errors do not replace each other (each says something else) but are bounded: the BAEngineLiterals.HUB_ERROR_SLOTS newest are kept."""
        self._errors = getattr(self, BAFieldConstants.VALIDATION_ERRORS, 0) + 1; self.put(f"{BAVocabularyConstants.SUBSCRIPTION_ERROR}{self._errors % BAEngineLiterals.HUB_ERROR_SLOTS}", msg)

    def close(self, code, reason=BAPatternConstants.EMPTY):
        self.close_code, self.close_reason = code, reason; self._wake.set()

    async def next(self):
        """Wait for something to send: -> list of messages, or None when the connection must be closed."""
        while True:
            if self.close_code is not None: return None
            if self._out:
                msgs = list(self._out.values()); self._out.clear(); return msgs
            self._wake.clear(); await self._wake.wait()
