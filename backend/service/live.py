"""Rules of the live connection (/api/ws): who may connect, what a message may ask for, and what each pushed topic contains.
The controller owns the socket; the engine hub owns the fan-out. Everything here is blocking and runs in a worker thread.

Messages from the browser (JSON): {"op":"sub"|"unsub","topic":"dashboard"|"state"|"book"|"changed", ...params} and {"op":"ping"}.
Messages to the browser: {"op":"ready"}, {"op":"pong"}, {"op":"dashboard"|"state"|"book"|"changed"|"error", ...}; dashboard/state/book carry the full state."""
import json, time
from urllib.parse import urlsplit

from ..engine import collector, hub
from ..repository import quotes, settings
from . import access, auth, books, dashboard as dash

TOPICS = ("dashboard", "state", "book", "changed")
MAX_MESSAGE = 4096


class Refused(Exception):
    """The connection is not allowed (or no longer): closed with this code. 4401 not logged in, 4403 forbidden."""
    def __init__(self, code, reason): super().__init__(reason); self.code, self.reason = code, reason


def _now(): return int(time.time() * 1000)


# ---- who may connect
def _host(value): return (value or "").split(",")[0].strip().lower()


def check_origin(origin, host, forwarded_host=None):
    """A browser always sends Origin on a WebSocket upgrade: it must be this site (host as the proxy passes it, else the forwarded host). Other clients send none."""
    if not origin: return
    try: o = urlsplit(origin).netloc.lower()
    except ValueError: o = ""
    if not o or o not in {_host(host), _host(forwarded_host)} - {""}: raise Refused(4403, "origin not allowed")


def authenticate(cookie, origin, host, forwarded_host=None):
    """-> (user, session_id) or Refused."""
    check_origin(origin, host, forwarded_host)
    return recheck(cookie)


def recheck(cookie):
    """Same test again while the socket is open: -> (user, session_id) or Refused."""
    r = auth.session_user(cookie)
    if not r: raise Refused(4401, "not logged in")
    if r[0].must_change_password: raise Refused(4403, "password change required")
    return r


# ---- what a message may ask for
def _int(v, what):
    if isinstance(v, bool) or not isinstance(v, int): raise ValueError(f"{what} must be a whole number")
    return v


def parse(user, msg):
    """Validated subscription request -> (topic, params, key). ValueError / PermissionError / LookupError carry the message for the browser."""
    topic = msg.get("topic")
    if topic not in TOPICS: raise ValueError(f"unknown topic: {topic!r}")
    if topic == "dashboard":
        uid = access.scope(user, None if msg.get("user_id") is None else _int(msg["user_id"], "user_id"))
        return topic, {"user_id": uid}, f"dashboard:{uid}"
    if topic == "book":
        mid = _int(msg.get("market_id"), "market_id"); depth = _int(msg.get("depth", 20), "depth"); depth = max(1, min(depth, settings.value("book.max_depth")))
        if not quotes.get_market(mid): raise LookupError(f"market {mid} not found")
        return topic, {"market_id": mid, "depth": depth}, f"book:{mid}:{depth}"
    return topic, {}, topic


def decode(text):
    """One text frame -> dict, or ValueError."""
    if len(text) > MAX_MESSAGE: raise ValueError("message too long")
    try: msg = json.loads(text)
    except ValueError: raise ValueError("message is not JSON")
    if not isinstance(msg, dict) or not isinstance(msg.get("op"), str): raise ValueError("message needs an op")
    return msg


# ---- what a topic contains (called by the hub)
def _dashboard(p): return {"op": "dashboard", "user_id": p["user_id"], "now": _now()} | dash.dashboard(p["user_id"])


def _state(p): return {"op": "state", "now": _now()} | collector.snapshot()


def _book(p):
    """-> (message, seconds until the next fetch): the cache time of the book kind, so one upstream call serves everybody."""
    b = books.market_book(p["market_id"], p["depth"])
    wait = 1 / settings.value("ws.push_hz") if b.get("source") == "stream" else settings.value(books.BOOK_TTL[b["kind"]]) + 0.05          # a streamed book is read from memory
    return {"op": "book", "market_id": p["market_id"], "depth": p["depth"], "now": _now()} | b, wait


hub.provide("dashboard", _dashboard)
hub.provide("state", _state)
hub.provide("book", _book)
