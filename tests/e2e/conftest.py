"""Live checks against the RUNNING stack (compose service `tests` reaches the frontend container at TEST_BASE_URL). They use the real data of the stack, so they
  - log in as the administrator TEST_ADMIN_USER / TEST_ADMIN_PASSWORD (docker/.env) only to create a temporary administrator (deleted at the end),
  - flip the feed switches and settings they test and put every one back as they found it (session teardown, also after a failure),
  - never touch the database directly (they are a client of the HTTP API and the websocket, like a browser).
Without TEST_ADMIN_PASSWORD every e2e test is skipped."""
import os, time, uuid

import pytest
import requests
from websockets.sync.client import connect

BASE = os.environ.get("TEST_BASE_URL", "http://frontend:8080").rstrip("/")
WS_URL = BASE.replace("http", "ws", 1) + "/api/ws"
ADMIN_USER = os.environ.get("TEST_ADMIN_USER", "admin")
ADMIN_PW = os.environ.get("TEST_ADMIN_PASSWORD", "")
FEED_KEYS = ("feed.enabled", "feed.stale_s", "collector.enabled", "collector.interval_s", "book.max_depth")


class Stack:
    def __init__(self, name, pw, admin):
        self.name, self.pw, self.admin = name, pw, admin
        self.s = requests.Session(); self.login()
        self.saved = None

    def login(self, password=None):
        r = self.s.post(f"{BASE}/api/auth/login", json={"login": self.name, "password": password or self.pw}); r.raise_for_status(); return r

    def call(self, method, path, **kw):
        r = getattr(self.s, method)(f"{BASE}/api/{path}", timeout=30, **kw); return r

    def get(self, path): r = self.call("get", path); r.raise_for_status(); return r.json()

    @property
    def cookie(self): return "th_session=" + self.s.cookies["th_session"]

    def ws(self, cookie=None, origin=BASE, **kw):
        headers = {"Origin": origin, **({"Cookie": cookie if cookie is not None else self.cookie} if cookie != "" else {})}
        return connect(WS_URL, additional_headers=headers, open_timeout=15, **kw)

    def feeds_off(self, timeout=40):
        """Start from the state the tests assume (every feed off) whatever the stack was doing: the master switch and every exchange switch go off, and the call
        returns when the state push says so. `snapshot()` was taken before, so `restore()` puts the user's own settings back at the end."""
        self.call("post", "feeds", json={"enabled": False})
        for e in self.get("exchanges"): self.call("patch", f"exchanges/{e['id']}", json={"stream_enabled": False})
        end = time.time() + timeout
        while time.time() < end:
            st = self.get("state")["feeds"]
            if not st["enabled"] and all(x.get("state") in ("off", "unsupported", None) for x in st["exchanges"].values()): return
            time.sleep(1)
        raise AssertionError(f"the feeds did not switch off: {self.get('state')['feeds']}")

    # ---- put things back as found
    def snapshot(self):
        self.saved = dict(exchanges={e["id"]: e["stream_enabled"] for e in self.get("exchanges")},
                          settings={x["key"]: (x["value"], x["is_default"]) for x in self.get("settings") if x["key"].startswith("feed.") or x["key"] in FEED_KEYS})

    def restore(self):
        if not self.saved: return
        for eid, on in self.saved["exchanges"].items(): self.call("patch", f"exchanges/{eid}", json={"stream_enabled": on})
        for key, (value, is_default) in self.saved["settings"].items():
            if key == "collector.enabled": self.call("post", "collector", json={"collecting": value}); continue
            self.call("delete", f"settings/{key}") if is_default else self.call("patch", "settings", json={"values": {key: value}})


@pytest.fixture(scope="session")
def stack():
    if not ADMIN_PW: pytest.skip("set TEST_ADMIN_PASSWORD in docker/.env to run the live checks against the running stack")
    admin = requests.Session()
    r = admin.post(f"{BASE}/api/auth/login", json={"login": ADMIN_USER, "password": ADMIN_PW})
    if r.status_code != 200: pytest.fail(f"cannot log in to {BASE} as {ADMIN_USER}: HTTP {r.status_code} {r.text[:100]} (TEST_ADMIN_USER / TEST_ADMIN_PASSWORD)")
    name, pw0, pw1 = "e2e-" + uuid.uuid4().hex[:8], "e2e-first-password-1", "e2e-final-password-2"
    r = admin.post(f"{BASE}/api/users", json={"username": name, "password": pw0, "is_admin": True}); r.raise_for_status(); uid = r.json()["id"]
    first = requests.Session(); first.post(f"{BASE}/api/auth/login", json={"login": name, "password": pw0}).raise_for_status()
    first.post(f"{BASE}/api/auth/password", json={"current_password": pw0, "new_password": pw1}).raise_for_status()
    st = Stack(name, pw1, admin); st.uid = uid; st.snapshot()
    try:
        src = next((w for w in admin.get(f"{BASE}/api/watchlist").json() if w["enabled"]), None)             # the dashboard shows the user's OWN watchlist: copy one watch to the test user (deleted with it)
        if src: st.call("post", "watchlist", json={"user_id": uid, "pair_id": src["pair_id"], "exchange_ids": src["exchange_ids"], "min_gap_bps": 0}).raise_for_status()
        yield st
    finally:
        st.restore()
        admin.delete(f"{BASE}/api/users/{uid}")


def recv_until(ws, pred, timeout=20.0):
    """Next message that satisfies pred (messages before it are dropped); TimeoutError when none arrives in time."""
    end = time.time() + timeout
    while True:
        left = end - time.time()
        if left <= 0: raise TimeoutError("no matching message")
        import json
        m = json.loads(ws.recv(timeout=left))
        if pred(m): return m
