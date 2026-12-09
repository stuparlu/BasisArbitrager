"""The live connection /api/ws: refusals, snapshots on subscribe, pushes after a collector cycle or a write, shared book loops, ending with the session.
No server and no network: the websocket is a fake object handed to the route function, the hub runs on the test's own event loop."""
import asyncio, json

import pytest
from starlette.websockets import WebSocketDisconnect

from backend.controller import BAWebSocketsController as ws_controller
from backend.engine.notifier.BAWebSocketsNotifierClient import BAWebSocketsNotifierClient as Client
from backend.engine import hub
from backend.repository import BASettingsRepository as settings_repo
from backend.service import BABooksService as books, BALiveService as live
from . import helpers as H


class FakeWS:
    def __init__(self, cookie=None, origin=None, host="app.test", forwarded=None):
        self.cookies = {"th_session": cookie} if cookie else {}
        self.headers = {k: v for k, v in (("origin", origin), ("host", host), ("x-forwarded-host", forwarded)) if v}
        self.inbox, self.sent, self.closed, self.accepted = asyncio.Queue(), [], None, False

    async def accept(self): self.accepted = True
    async def receive_text(self):
        t = await self.inbox.get()
        if t is None: raise WebSocketDisconnect()
        return t
    async def send_text(self, t): self.sent.append(json.loads(t))
    async def close(self, code=1000, reason=""): self.closed = (code, reason)

    def say(self, **msg): self.inbox.put_nowait(json.dumps(msg))
    def of(self, op): return [m for m in self.sent if m["op"] == op]

    async def wait(self, pred, timeout=3.0):
        for _ in range(int(timeout / 0.01)):
            hit = [m for m in self.sent if pred(m)]
            if hit: return hit[-1]
            await asyncio.sleep(0.01)
        raise AssertionError(f"nothing matched in {timeout}s; got {self.sent}")


def token(c): return c.cookie.split("=", 1)[1]


async def connect(c, **kw):
    ws = FakeWS(token(c) if c.cookie else None, **kw); task = asyncio.create_task(ws_controller.connect(ws)); return ws, task


async def disconnect(ws, task):
    ws.inbox.put_nowait(None); await asyncio.wait_for(task, 3)


async def off_thread(fn, *a): return await asyncio.get_running_loop().run_in_executor(None, fn, *a)


@pytest.fixture(autouse=True)
def clean_hub():
    yield
    hub.clients.clear(); hub.loop = None; hub._last.clear()


def run(coro): return asyncio.run(coro)


# ---- who may connect
def test_refused_without_login_with_a_foreign_origin_and_while_a_password_change_is_pending(client, anon):
    async def go():
        ws, t = await connect(anon); await t; assert ws.accepted and ws.closed[0] == 4401
        ws, t = await connect(client, origin="https://evil.example", host="app.test"); await t; assert ws.closed[0] == 4403
        assert hub.clients == set()
    run(go())
    client.post("/api/users", {"username": "newbie", "password": "newbie-password-1"})
    nb = client.fork(); assert nb.login("newbie", "newbie-password-1")[0] == 200
    async def go2():
        ws, t = await connect(nb); await t; assert ws.closed[0] == 4403
    run(go2())


def test_origin_must_match_the_host_or_the_forwarded_host(client):
    live.check_origin(None, "app.test"); live.check_origin("https://app.test", "app.test"); live.check_origin("http://APP.test:8080", "app.test:8080")
    live.check_origin("https://public.example", "backend.internal", "public.example, other")      # behind a proxy that keeps no Host
    for origin, host, fwd in (("https://x.example", "app.test", None), ("null", "app.test", None), ("https://app.test", "other.test", None), ("https://x.example", "app.test", "y.example")):
        with pytest.raises(live.Refused) as e: live.check_origin(origin, host, fwd)
        assert e.value.code == 4403


def test_same_origin_connects_and_says_ready(client):
    async def go():
        ws, t = await connect(client, origin="https://app.test"); await ws.wait(lambda m: m["op"] == "ready")
        assert len(hub.clients) == 1; await disconnect(ws, t); assert hub.clients == set() and hub.loop is None
    run(go())


# ---- snapshots and pushes
def test_subscribe_sends_a_full_snapshot_and_a_cycle_pushes_again(client, fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]])
    async def go():
        ws, t = await connect(client)
        ws.say(op="sub", topic="state"); ws.say(op="sub", topic="dashboard")
        st = await ws.wait(lambda m: m["op"] == "state"); d = await ws.wait(lambda m: m["op"] == "dashboard")
        assert st["collecting"] is False and "now" in st and d["user_id"] == 1 and len(d["watches"]) == 1 and d["state"]["interval_s"] == 10
        n = len(ws.of("dashboard")); await off_thread(hub.notify)                       # what the collector does after a cycle
        await ws.wait(lambda m: m["op"] == "dashboard" and len(ws.of("dashboard")) > n)
        await disconnect(ws, t)
    run(go())


def test_collector_cycle_notifies_the_hub(client, fakes, monkeypatch):
    from backend.engine import collector
    seen = []; monkeypatch.setattr(hub, "notify", lambda: seen.append(1))
    collector.run_cycle(); assert seen == [1]


def test_a_hub_failure_does_not_break_the_cycle_logic_and_notify_without_clients_is_a_noop(client):
    hub.notify(); hub.changed("pairs"); hub.drop_user(1); hub.drop_session(1)             # nobody connected: nothing happens, nothing raises


def test_a_write_pushes_changed_to_subscribed_tabs_and_refreshes_the_dashboard(client, fakes):
    async def go():
        ws, t = await connect(client); ws.say(op="sub", topic="changed"); ws.say(op="sub", topic="dashboard")
        await ws.wait(lambda m: m["op"] == "dashboard"); n = len(ws.of("dashboard"))
        assert (await off_thread(client.post, "/api/users", {"username": "carol"}))[0] == 200
        assert (await ws.wait(lambda m: m["op"] == "changed"))["what"] == "users"
        await ws.wait(lambda m: m["op"] == "dashboard" and len(ws.of("dashboard")) > n)
        s, _ = await off_thread(client.post, "/api/users", {"username": " "}); assert s == 400            # a failed write announces nothing
        await asyncio.sleep(0.2); assert len(ws.of("changed")) == 1
        await disconnect(ws, t)
    run(go())


def test_latest_message_wins_per_subscription():
    async def go():
        c = Client(object(), 1); c.put("a", 1); c.put("b", 2); c.put("a", 3)
        assert await c.next() == [2, 3]                                  # one slot per key, newest value, no queue growth
        c.close(4401, "x"); assert await c.next() is None
    run(go())


# ---- subscriptions are checked
def test_bad_messages_and_foreign_data_get_an_error_and_the_socket_stays_open(client):
    client.post("/api/users", {"username": "bob", "password": "bob-password-123"})
    bob = client.fork(); bob.login("bob", "bob-password-123"); bob.post("/api/auth/password", {"current_password": "bob-password-123", "new_password": "bob-password-456"}); bob_id = bob.get("/api/auth/me")[1]["id"]
    async def go():
        ws, t = await connect(bob)
        for raw in ("not json", json.dumps([1]), json.dumps({"op": 5}), json.dumps({"op": "dance"}), "x" * 5000): ws.inbox.put_nowait(raw)
        ws.say(op="sub", topic="nope"); ws.say(op="sub", topic="dashboard", user_id=1); ws.say(op="sub", topic="dashboard", user_id=True)
        ws.say(op="sub", topic="book", market_id=999); ws.say(op="sub", topic="book", market_id="1")
        await ws.wait(lambda m: len(ws.of("error")) >= 1); await asyncio.sleep(0.4)
        errors = [m["message"] for m in ws.of("error")]
        assert any("JSON" in e for e in errors) and any("op" in e for e in errors) and any("unknown topic" in e for e in errors)
        assert any("your own data" in e for e in errors) and any("999 not found" in e for e in errors) and any("whole number" in e for e in errors) and any("too long" in e for e in errors)
        assert ws.of("dashboard") == [] and not ws.closed
        ws.say(op="sub", topic="dashboard"); d = await ws.wait(lambda m: m["op"] == "dashboard"); assert d["user_id"] == bob_id
        ws.say(op="ping"); await ws.wait(lambda m: m["op"] == "pong")
        await disconnect(ws, t)
    run(go())


def test_an_admin_may_watch_another_users_dashboard(client):
    uid = client.post("/api/users", {"username": "dave"})[1]["id"]
    async def go():
        ws, t = await connect(client); ws.say(op="sub", topic="dashboard", user_id=uid)
        assert (await ws.wait(lambda m: m["op"] == "dashboard"))["user_id"] == uid; await disconnect(ws, t)
    run(go())


# ---- live books: the subscription registers the demand, the collector cycle fills the store, the hub pushes the change
def test_a_book_subscription_answers_at_once_and_the_cycle_pushes_the_refresh(client, fakes):
    import time
    from backend.engine import memory
    from backend.engine.monitoring.orchestrator import scheduler
    memory.clear(); w = H.world(); m = w["m_a"]
    async def go():
        ws, t = await connect(client); ws.say(op="sub", topic="book", market_id=m, depth=3)
        msg = await ws.wait(lambda x: x["op"] == "book")
        assert msg["market_id"] == m and msg["depth"] == 3 and msg["pending"] is True and msg["bids"] == []          # nothing fetched by the request
        assert memory.wanted_books(int(time.time() * 1000)) == {m: 3}
        scheduler.run(time.time()); hub.notify()
        msg = await ws.wait(lambda x: x["op"] == "book" and x["pending"] is False, 3)
        assert len(msg["bids"]) == 3 and msg["summary"]["bid"] == 100.0 and msg["age_s"] is not None and msg["market"]["exchange"] == "bybit"
        await disconnect(ws, t)
    run(go())


def test_two_tabs_watching_one_market_cost_one_fetch_at_the_deepest_depth(client, fakes):
    import time
    from backend.engine import memory
    from backend.engine.monitoring.orchestrator import scheduler
    memory.clear(); w = H.world(); m = w["m_a"]
    async def go():
        a, ta = await connect(client); b, tb = await connect(client)
        for ws, d in ((a, 3), (b, 20)): ws.say(op="sub", topic="book", market_id=m, depth=d)
        for ws in (a, b): assert (await ws.wait(lambda x: x["op"] == "book"))["pending"] is True
        assert memory.wanted_books(int(time.time() * 1000)) == {m: 20}                                             # the deepest depth wins
        scheduler.run(time.time()); hub.notify()
        await b.wait(lambda x: x["op"] == "book" and x["pending"] is False, 3)
        assert len([c for c in fakes["bybit"].calls if c[0] == "book"]) == 1                                       # one call, two viewers
        await disconnect(a, ta); await disconnect(b, tb)
        assert memory.wanted_books(int(time.time() * 1000) + 60_000) == {}                                         # demand expires by itself
    run(go())


def test_a_book_error_shows_in_the_state_push_not_in_the_book_message(client, fakes):
    import time
    from backend.engine import collector, memory
    memory.clear(); w = H.world(); m = w["m_a"]
    def boom(*a): raise ConnectionError("down")
    fakes["bybit"].book = boom
    async def go():
        ws, t = await connect(client); ws.say(op="sub", topic="state"); ws.say(op="sub", topic="book", market_id=m)
        await ws.wait(lambda x: x["op"] == "state"); await ws.wait(lambda x: x["op"] == "book")
        collector.run_cycle(); hub.notify()
        st = await ws.wait(lambda x: x["op"] == "state" and str(m) in json.dumps(x.get("errors") or {}), 3)
        assert any("ConnectionError: down" in v for v in st["errors"].values())        # keys become strings on the wire
        await disconnect(ws, t)
    run(go())


# ---- sessions end connections
def _member(client, name):
    """A normal user who already chose their own password: -> (id, logged-in client)."""
    uid = client.post("/api/users", {"username": name, "password": f"{name}-password-1"})[1]["id"]
    c = client.fork(); assert c.login(name, f"{name}-password-1")[0] == 200
    assert c.post("/api/auth/password", {"current_password": f"{name}-password-1", "new_password": f"{name}-password-2"})[0] == 200
    return uid, c


def test_logout_closes_the_live_connection(client):
    uid, c = _member(client, "erin")
    async def go():
        ws, t = await connect(c); await ws.wait(lambda m: m["op"] == "ready")
        await off_thread(c.post, "/api/auth/logout"); await asyncio.wait_for(t, 3); assert ws.closed[0] == 4401
    run(go())


@pytest.mark.parametrize("how", ["delete", "deactivate", "set_password"])
def test_deleting_deactivating_or_resetting_the_password_of_a_user_closes_their_connections(client, how):
    uid, c = _member(client, "gus")
    async def go():
        ws, t = await connect(c); await ws.wait(lambda m: m["op"] == "ready")
        if how == "delete": s, _ = await off_thread(client.delete, f"/api/users/{uid}")
        elif how == "deactivate": s, _ = await off_thread(client.patch, f"/api/users/{uid}", {"is_active": False})
        else: s, _ = await off_thread(client.post, f"/api/users/{uid}/password", {"new_password": "gus-password-3"})
        assert s == 200; await asyncio.wait_for(t, 3); assert ws.closed[0] == 4401
    run(go())


def test_own_password_change_keeps_this_tab_and_ends_the_other_sessions(client):
    client.post("/api/users", {"username": "fay", "password": "fay-password-123"})
    first = client.fork(); first.login("fay", "fay-password-123"); first.post("/api/auth/password", {"current_password": "fay-password-123", "new_password": "fay-password-000"})
    a, b = client.fork(), client.fork(); a.login("fay", "fay-password-000"); b.login("fay", "fay-password-000")
    async def go():
        wa, ta = await connect(a); wb, tb = await connect(b); await wa.wait(lambda m: m["op"] == "ready"); await wb.wait(lambda m: m["op"] == "ready")
        assert (await off_thread(a.post, "/api/auth/password", {"current_password": "fay-password-000", "new_password": "fay-password-456"}))[0] == 200
        await asyncio.wait_for(tb, 3); assert wb.closed[0] == 4401 and not ta.done()
        await disconnect(wa, ta)
    run(go())


def test_a_session_that_ended_quietly_is_found_by_the_periodic_recheck(client, monkeypatch):
    from backend.database import tx
    real = settings_repo.value; monkeypatch.setattr(settings_repo, "value", lambda k: 0.05 if k == "ws.recheck_s" else real(k))
    async def go():
        ws, t = await connect(client); await ws.wait(lambda m: m["op"] == "ready"); assert not t.done()
        with tx() as c: c.execute("DELETE FROM sessions")
        await asyncio.wait_for(t, 3); assert ws.closed[0] == 4401
    run(go())


def test_the_route_is_registered_and_is_the_only_public_looking_one():
    from backend.BAApplication import application as app
    from fastapi.routing import APIWebSocketRoute
    def walk(routes):
        for r in routes:
            if isinstance(r, APIWebSocketRoute): yield r
            sub = getattr(r, "original_router", None)
            if sub: yield from walk(sub.routes)
    assert [r.path for r in walk(app.routes)] == ["/api/ws"]
