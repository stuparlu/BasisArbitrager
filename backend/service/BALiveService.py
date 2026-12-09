"""Rules of the live connection (/api/ws): who may connect, what a message may ask for, and what each pushed topic contains.
The controller owns the socket; the engine hub owns the fan-out. Everything here is blocking and runs in a worker thread.

Messages from the browser (JSON): {"op":"sub"|"unsub","topic":"dashboard"|"state"|"book"|"changed", ...params} and {"op":"ping"}.
Messages to the browser: {"op":"ready"}, {"op":"pong"}, {"op":"dashboard"|"state"|"book"|"changed"|"error", ...}; dashboard/state/book carry the full state."""
import json, time
from urllib.parse import urlsplit

from ..engine import collector, hub
from ..repository.BAQuotesRepository import BAQuotesRepository as quotes
from ..repository.BASettingsRepository import BASettingsRepository as settings
from .BAAccessService import BAAccessService as access
from .BAAuthenticationService import BAAuthenticationService as auth
from .BABooksService import BABooksService as books
from .BADashboardService import BADashboardService as dash
from ..common.constants.BAErrorsConstants import BAErrorsConstants
from ..common.constants.BAWebSocketConstants import BAWebSocketConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants

TOPICS = (BAFieldConstants.DASHBOARD, BAFieldConstants.STATE, BAFieldConstants.BOOK, BAFieldConstants.CHANGED)
MAX_MESSAGE = 4096


class Refused(Exception):
    """The connection is not allowed (or no longer): closed with this code. 4401 not logged in, 4403 forbidden."""
    def __init__(self, code, reason): super().__init__(reason); self.code, self.reason = code, reason


def _now(): return int(time.time() * 1000)


# ---- who may connect
def _host(value): return (value or BAPatternConstants.EMPTY).split(BAPatternConstants.COMMA)[0].strip().lower()


def check_origin(origin, host, forwarded_host=None):
    """A browser always sends Origin on a WebSocket upgrade: it must be this site (host as the proxy passes it, else the forwarded host). Other clients send none."""
    if not origin: return
    try: o = urlsplit(origin).netloc.lower()
    except ValueError: o = BAPatternConstants.EMPTY
    if not o or o not in {_host(host), _host(forwarded_host)} - {BAPatternConstants.EMPTY}: raise Refused(4403, BAWebSocketConstants.ws.close.originNotAllowed)


def authenticate(cookie, origin, host, forwarded_host=None):
    """-> (user, session_id) or Refused."""
    check_origin(origin, host, forwarded_host)
    return recheck(cookie)


def recheck(cookie):
    """Same test again while the socket is open: -> (user, session_id) or Refused."""
    r = auth.session_user(cookie)
    if not r: raise Refused(4401, BAWebSocketConstants.ws.close.notLoggedIn)
    if r[0].must_change_password: raise Refused(4403, BAWebSocketConstants.ws.close.passwordChange)
    return r


# ---- what a message may ask for
def _int(v, what):
    if isinstance(v, bool) or not isinstance(v, int): raise BABadRequestError(BAErrorsConstants.errors.live.wholeNumber, what=what)
    return v


def parse(user, msg):
    """Validated subscription request -> (topic, params, key). ValueError / PermissionError / LookupError carry the message for the browser."""
    topic = msg.get(BAFieldConstants.TOPIC)
    if topic not in TOPICS: raise BABadRequestError(BAErrorsConstants.errors.live.unknownTopic, topic=repr(topic))
    if topic == BAFieldConstants.DASHBOARD:
        uid = access.scope(user, None if msg.get(BAFieldConstants.USER_ID) is None else _int(msg[BAFieldConstants.USER_ID], BAErrorsConstants.errors.common.what.userId))
        return topic, {BAFieldConstants.USER_ID: uid}, f"{BAVocabularyConstants.SUBSCRIPTION_DASHBOARD}{uid}"
    if topic == BAFieldConstants.BOOK:
        mid = _int(msg.get(BAFieldConstants.MARKET_ID), BAErrorsConstants.errors.common.what.marketId); depth = _int(msg.get(BAFieldConstants.DEPTH, 20), BAErrorsConstants.errors.common.what.depth); depth = max(1, min(depth, settings.value(BASettingKeyConstants.BOOK_MAX_DEPTH)))
        if not quotes.get_market(mid): raise BANotFoundError(BAErrorsConstants.errors.live.marketNotFound, mid=mid)
        return topic, {BAFieldConstants.MARKET_ID: mid, BAFieldConstants.DEPTH: depth}, f"{BAVocabularyConstants.SUBSCRIPTION_BOOK}{mid}{BAPatternConstants.COLON}{depth}"
    return topic, {}, topic


def decode(text):
    """One text frame -> dict, or ValueError."""
    if len(text) > MAX_MESSAGE: raise BABadRequestError(BAErrorsConstants.errors.live.tooLong)
    try: msg = json.loads(text)
    except ValueError: raise BABadRequestError(BAErrorsConstants.errors.live.notJson)
    if not isinstance(msg, dict) or not isinstance(msg.get(BAFieldConstants.OP), str): raise BABadRequestError(BAErrorsConstants.errors.live.needOp)
    return msg


# ---- what a topic contains (called by the hub)
def _dashboard(p): return {BAFieldConstants.OP: BAFieldConstants.DASHBOARD, BAFieldConstants.USER_ID: p[BAFieldConstants.USER_ID], BAFieldConstants.NOW: _now()} | dash.dashboard(p[BAFieldConstants.USER_ID])


def _state(p): return {BAFieldConstants.OP: BAFieldConstants.STATE, BAFieldConstants.NOW: _now()} | collector.snapshot()


def _book(p):
    """-> (message, seconds until the next fetch): the cache time of the book kind, so one upstream call serves everybody."""
    b = books.market_book(p[BAFieldConstants.MARKET_ID], p[BAFieldConstants.DEPTH])
    wait = 1 / settings.value(BASettingKeyConstants.WS_PUSH_HZ) if b.get(BAFieldConstants.SOURCE) == BAFieldConstants.STREAM else settings.value(books.BOOK_TTL[b[BAFieldConstants.KIND]]) + 0.05          # a streamed book is read from memory
    return {BAFieldConstants.OP: BAFieldConstants.BOOK, BAFieldConstants.MARKET_ID: p[BAFieldConstants.MARKET_ID], BAFieldConstants.DEPTH: p[BAFieldConstants.DEPTH], BAFieldConstants.NOW: _now()} | b, wait


hub.provide(BAFieldConstants.DASHBOARD, _dashboard)
hub.provide(BAFieldConstants.STATE, _state)
hub.provide(BAFieldConstants.BOOK, _book)
