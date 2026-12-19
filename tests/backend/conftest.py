"""Test setup. The suite runs against a SCRATCH PostgreSQL (the tests-db service of the compose profile `test`): every table is EMPTIED between tests,
so it refuses to start unless BASISARBITRAGER_TEST_DB=scratch is set (compose sets it only for tests-db) and DB_SOCKET_DIR names that server.
  docker compose up tests            (inside the tests image the entry point is tests/docker/run-tests.sh)
No test touches the network: exchange adapters are replaced by fakes, and HTTP is mocked where the real adapters are tested.
The database module reads its environment at import, so it is set here before anything from `backend` is imported."""
import asyncio, json, os, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # app/ (in the tests image: /app): holds backend/, data/migrations/, frontend/, tests/
sys.path.insert(0, str(ROOT))
if os.environ.get("BASISARBITRAGER_TEST_DB") != "scratch":
    sys.exit("refusing to run: every table of the database is EMPTIED between tests. Point DB_SOCKET_DIR at a scratch postgres and set BASISARBITRAGER_TEST_DB=scratch (the compose service tests-db does).")
os.environ.pop("BASISARBITRAGER_VERSION", None)
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"] = "test-admin-password"        # seeds the administrator after every reset (no random password in the log)

import pytest

from backend import database as db
from backend.common.literals.BASecurityLiterals import BASecurityLiterals as security
from backend.engine import exchange as adapters
from backend.engine.exchange.common import BADexExchange as DexExchange
from backend.engine.exchange.common import BAExchange as Exchange
from backend.repository import BADatabaseRepository as dbrepo, BASettingsRepository as settings_repo
from backend.common.logger import BALogger


@pytest.fixture(scope="session", autouse=True)
def _migrated():
    db.init()
    mp = pytest.MonkeyPatch(); mp.setattr(dbrepo, "vacuum", lambda: None); mp.setattr(security, "SCRYPT_N", 16)      # reset() would VACUUM after every test otherwise; tiny scrypt cost: tests hash a lot
    yield
    mp.undo()


@pytest.fixture(autouse=True)
def quiet_logger(tmp_path):
    """The one logger writes into a temporary folder of this test: the repository never collects log files, and the sink (open
    files, day, retention) starts clean, because it is class state shared by every instance. Requested by `clean_db` below, so
    the redirect happens BEFORE the first reset: a reset seeds the administrator and that notice goes through the logger too."""
    from backend.common.logger import BALogger
    BALogger._close(); BALogger.directory = tmp_path / "logs"
    BALogger._day = BALogger._retain = None; BALogger._reported = True
    yield
    BALogger._close(); BALogger.directory = None


@pytest.fixture(autouse=True)
def clean_db(_migrated, quiet_logger):
    """Every test starts from the first-start state: only user 'admin', no settings. The reset seeds the administrator and that
    notice goes through the logger, so the log folder of this test is emptied afterwards: a test sees only its own records."""
    dbrepo.reset(); settings_repo.invalidate()
    from backend.engine import collector, memory
    from backend.engine.notifier import event_notifier
    memory.clear(); collector.reset(); event_notifier.reset()                    # the engine's singletons: nothing from the previous test
    BALogger._close(); shutil.rmtree(BALogger.directory, ignore_errors=True)
    BALogger._day = BALogger._retain = None                                     # the setup's own record may have opened today's files already
    yield


class D:
    """Equal to an error body whose plain `detail` text is `text`, whatever key and parameters it carries (errors answer {detail, error: {key, params}})."""
    def __init__(self, text): self.text = text
    def __eq__(self, other): return isinstance(other, dict) and other.get("detail") == self.text
    def __repr__(self): return f"D({self.text!r})"


class FakeExchange(Exchange):
    """Adapter without a network. `quotes` maps market_symbol -> quote dict (or an Exception to raise)."""
    def __init__(self, name):
        self.name, self.quotes, self.known, self.calls, self.books = name, {}, None, [], {}

    @staticmethod
    def key(m): return m["market_symbol"] or m["base_address"]              # a dex market has no symbol: its base token address plays that part

    def fetch(self, m):
        self.calls.append(("fetch", self.key(m)))
        q = self.quotes[self.key(m)]
        if isinstance(q, Exception): raise q
        return dict(q)

    def book(self, m, depth):
        self.calls.append(("book", self.key(m), depth))
        return dict(self.books.get(self.key(m)) or dict(kind="orderbook", bids=[[100.0, 1.0]] * depth, asks=[[101.0, 1.0]] * depth))

    def describe_token(self, api_base, address, chain=None):
        self.calls.append(("describe_token", address))
        if address not in getattr(self, "token_info", {}): raise ValueError(f"{self.name} does not know that token address")
        return self.token_info[address]

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        symbol = symbol or tokens[0].address
        self.calls.append(("validate", symbol))
        if self.known is not None and symbol not in self.known: raise ValueError(f"{self.name} has no symbol {symbol}")

    def check_account(self, credentials, is_demo):
        return ("api_key" in credentials, "fake check")


@pytest.fixture
def fakes(monkeypatch):
    """bybit / binance / jupiter replaced by FakeExchange objects for the test."""
    f = {n: (FakeDexExchange if n in ("jupiter", "kyberswap", "velora") else FakeExchange)(n) for n in ("bybit", "binance", "jupiter", "kyberswap", "velora")}
    for n, a in f.items():
        monkeypatch.setitem(adapters.ADAPTERS, n, a)                          # no REST: every call stays in the test
    return f


class FakeDexExchange(FakeExchange, DexExchange):
    """A fake that IS a DexExchange (so its dex.<name>.* settings, gas and quote age apply) but never touches the network."""
    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None): raise AssertionError("a fake DEX never quotes")


class Client:
    """In-process HTTP client for the ASGI app (starlette's TestClient needs httpx, which is not installed). The lifespan does not run:
    the collector stays off and the database is the one the fixtures prepared."""
    def __init__(self):
        from backend.BAApplication import application as app
        self.app, self.cookie, self.headers = app, None, {}

    def login(self, login, password):
        """POST /api/auth/login; keeps the session cookie on success (the cookie jar of this client)."""
        s, body = self.post("/api/auth/login", {"login": login, "password": password})
        return s, body

    def relogin(self):
        """Log the administrator in again after a test wiped the database (sessions are gone; the seeded password is the test one)."""
        from backend.repository import BAAuthenticationRepository as auth_repo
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
    from backend.repository import BAAuthenticationRepository as auth_repo
    auth_repo.clear_must_change(1)
    c = Client(); assert c.login("admin", ADMIN_PASSWORD)[0] == 200
    return c
