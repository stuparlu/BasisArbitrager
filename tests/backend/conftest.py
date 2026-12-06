"""Test setup. The suite runs against a SCRATCH PostgreSQL (the tests-db service of the compose profile `test`): every table is EMPTIED between tests,
so it refuses to start unless BASISARBITRAGER_TEST_DB=scratch is set (compose sets it only for tests-db) and DB_SOCKET_DIR names that server.
  docker compose up tests            (inside the tests image the entry point is tests/docker/run-tests.sh)
No test touches the network: exchange adapters are replaced by fakes, and HTTP is mocked where the real adapters are tested.
The database module reads its environment at import, so it is set here before anything from `backend` is imported."""
import asyncio, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # app/ (in the tests image: /app): holds backend/, data/migrations/, frontend/, tests/
sys.path.insert(0, str(ROOT))
if os.environ.get("BASISARBITRAGER_TEST_DB") != "scratch":
    sys.exit("refusing to run: every table of the database is EMPTIED between tests. Point DB_SOCKET_DIR at a scratch postgres and set BASISARBITRAGER_TEST_DB=scratch (the compose service tests-db does).")
os.environ.pop("BASISARBITRAGER_VERSION", None)
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"] = "test-admin-password"        # seeds the administrator after every reset (no random password in the log)

import pytest

from backend import db
from backend.util import security
from backend.engine import exchanges as adapters
from backend.engine.exchanges.common.base import Exchange
from backend.repository import database as dbrepo, settings as settings_repo


@pytest.fixture(scope="session", autouse=True)
def _migrated():
    db.init()
    mp = pytest.MonkeyPatch(); mp.setattr(dbrepo, "vacuum", lambda: None); mp.setattr(security, "SCRYPT_N", 16)      # reset() would VACUUM after every test otherwise; tiny scrypt cost: tests hash a lot
    yield
    mp.undo()


@pytest.fixture(autouse=True)
def clean_db(_migrated):
    """Every test starts from the first-start state: only user 'admin', no settings."""
    dbrepo.reset(); settings_repo.invalidate()
    from backend.engine.scheduler import scheduler, Registry
    scheduler.registry = Registry()                                              # the scheduler is a module singleton: no records from the previous test
    yield


class FakeExchange(Exchange):
    """Adapter without a network. `quotes` maps market_symbol -> quote dict (or an Exception to raise)."""
    def __init__(self, name):
        self.name, self.quotes, self.known, self.calls, self.books = name, {}, None, [], {}

    def fetch(self, m):
        self.calls.append(("fetch", m["market_symbol"]))
        q = self.quotes[m["market_symbol"]]
        if isinstance(q, Exception): raise q
        return dict(q)

    def book(self, m, depth):
        self.calls.append(("book", m["market_symbol"], depth))
        return dict(self.books.get(m["market_symbol"]) or dict(kind="orderbook", bids=[[100.0, 1.0]] * depth, asks=[[101.0, 1.0]] * depth))

    def validate(self, ex, market_type, symbol, quote):
        self.calls.append(("validate", symbol))
        if self.known is not None and symbol not in self.known: raise ValueError(f"{self.name} has no symbol {symbol}")

    def check_account(self, credentials, is_demo):
        return ("api_key" in credentials, "fake check")


@pytest.fixture
def fakes(monkeypatch):
    """bybit / binance / jupiter replaced by FakeExchange objects for the test."""
    f = {n: FakeExchange(n) for n in ("bybit", "binance", "jupiter")}
    for n, a in f.items():
        real = adapters.ADAPTERS[n]                                           # no REST, but the venue's websocket protocol is the real one (pure functions)
        for attr in ("streamable", "stream_group", "stream_url", "stream_topic", "stream_subscribe", "stream_ping", "stream_parse", "book_stream"): setattr(a, attr, getattr(real, attr))
        monkeypatch.setitem(adapters.ADAPTERS, n, a)
    return f


class Client:
    """In-process HTTP client for the ASGI app (starlette's TestClient needs httpx, which is not installed). The lifespan does not run:
    the collector stays off and the database is the one the fixtures prepared."""
    def __init__(self):
        from backend.app import app
        self.app, self.cookie, self.headers = app, None, {}

    def login(self, login, password):
        """POST /api/auth/login; keeps the session cookie on success (the cookie jar of this client)."""
        s, body = self.post("/api/auth/login", {"login": login, "password": password})
        return s, body

    def relogin(self):
        """Log the administrator in again after a test wiped the database (sessions are gone; the seeded password is the test one)."""
        from backend.repository import auth as auth_repo
        auth_repo.clear_must_change(1); self.cookie = None
        assert self.login("admin", ADMIN_PASSWORD)[0] == 200

    def fork(self): return Client()          # a second browser: its own cookie jar

    def _call(self, method, path, body=b"", ctype="application/json"):
        sent, out = [False], {"body": b"", "headers": {}}
        async def receive():
            if not sent[0]: sent[0] = True; return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.sleep(3600)
        async def send(m):
            if m["type"] == "http.response.start":
                out["status"] = m["status"]; out["headers"] = {k.decode().lower(): v.decode() for k, v in m["headers"]}
                for k, v in m["headers"]:
                    if k == b"set-cookie":
                        name, _, rest = v.decode().partition("="); val = rest.split(";")[0]
                        self.cookie = None if not val or "Max-Age=0" in v.decode() else f"{name}={val}"
            elif m["type"] == "http.response.body": out["body"] += m.get("body", b"")
        p, _, q = path.partition("?")
        asyncio.run(self.app({"type": "http", "method": method, "path": p, "query_string": q.encode(), "headers": [(b"content-type", ctype.encode())] + ([(b"cookie", self.cookie.encode())] if self.cookie else []) + [(k.encode(), v.encode()) for k, v in self.headers.items()],
                              "http_version": "1.1", "scheme": "http", "server": ("t", 80), "client": ("c", 1), "root_path": ""}, receive, send))
        return out

    def request(self, method, path, body=None):
        o = self._call(method, path, json.dumps(body).encode() if body is not None else b"")
        try: data = json.loads(o["body"])
        except ValueError: data = o["body"]
        return o["status"], data

    def get(self, path): return self.request("GET", path)
    def post(self, path, body=None): return self.request("POST", path, body)
    def patch(self, path, body=None): return self.request("PATCH", path, body)
    def put(self, path, body=None): return self.request("PUT", path, body)
    def delete(self, path): return self.request("DELETE", path)
    def raw(self, method, path, body=b""): return self._call(method, path, body, "application/octet-stream")


@pytest.fixture
def anon(fakes):
    """A browser that is not logged in."""
    return Client()


@pytest.fixture
def client(fakes):
    """The administrator, logged in through the real login route (the first-login password change is skipped here)."""
    from backend.repository import auth as auth_repo
    auth_repo.clear_must_change(1)
    c = Client(); assert c.login("admin", ADMIN_PASSWORD)[0] == 200
    return c
