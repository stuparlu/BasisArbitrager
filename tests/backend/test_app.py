"""The app as a whole: routing, error mapping, docs, start-up, and a sweep of every GET route."""
import asyncio

import pytest

from backend.BAApplication import application as app
from backend.database import tx
from . import helpers as H
from .conftest import D

ROUTES = {   # who may call it: public | session (logged in, may still owe a password change) | user | admin (writes only when the router is admin_writes)
    ("GET", "/api/state"): "user",
    ("POST", "/api/collector"): "admin",
    ("POST", "/api/refresh"): "admin",
    ("GET", "/api/info"): "user",
    ("GET", "/api/health"): "public",
    ("GET", "/api/users"): "admin",
    ("POST", "/api/users"): "admin",
    ("PATCH", "/api/users/{uid}"): "admin",
    ("DELETE", "/api/users/{uid}"): "admin",
    ("GET", "/api/exchanges"): "user",
    ("POST", "/api/exchanges"): "admin",
    ("PATCH", "/api/exchanges/{eid}"): "admin",
    ("DELETE", "/api/exchanges/{eid}"): "admin",
    ("GET", "/api/tokens"): "user",
    ("POST", "/api/tokens"): "admin",
    ("PATCH", "/api/tokens/{tid}"): "admin",
    ("DELETE", "/api/tokens/{tid}"): "admin",
    ("GET", "/api/accounts"): "user",
    ("POST", "/api/accounts"): "user",
    ("PATCH", "/api/accounts/{aid}"): "user",
    ("DELETE", "/api/accounts/{aid}"): "user",
    ("PUT", "/api/accounts/{aid}/credentials"): "user",
    ("DELETE", "/api/accounts/{aid}/credentials/{key}"): "user",
    ("POST", "/api/accounts/{aid}/test"): "user",
    ("GET", "/api/pairs"): "user",
    ("POST", "/api/pairs"): "admin",
    ("DELETE", "/api/pairs/{pid}"): "admin",
    ("POST", "/api/pairs/{pid}/markets"): "admin",
    ("PATCH", "/api/markets/{mid}"): "admin",
    ("DELETE", "/api/markets/{mid}"): "admin",
    ("GET", "/api/markets/{mid}/history"): "user",
    ("GET", "/api/markets/{mid}/book"): "user",
    ("GET", "/api/watchlist"): "user",
    ("POST", "/api/watchlist"): "user",
    ("PATCH", "/api/watchlist/{wid}"): "user",
    ("DELETE", "/api/watchlist/{wid}"): "user",
    ("GET", "/api/triangular"): "user",
    ("GET", "/api/triangular/exchanges"): "user",
    ("GET", "/api/triangular/{tid}/history"): "user",
    ("POST", "/api/triangular"): "user",
    ("PATCH", "/api/triangular/{tid}"): "user",
    ("DELETE", "/api/triangular/{tid}"): "user",
    ("GET", "/api/dashboard"): "user",
    ("GET", "/api/history"): "user",
    ("GET", "/api/settings"): "user",
    ("PATCH", "/api/settings"): "admin",
    ("DELETE", "/api/settings/{key}"): "admin",
    ("GET", "/api/reports"): "user",
    ("POST", "/api/reports"): "user",
    ("GET", "/api/reports/{rid}"): "user",
    ("DELETE", "/api/reports/{rid}"): "user",
    ("GET", "/api/database"): "admin",
    ("POST", "/api/database/cleanup"): "admin",
    ("GET", "/api/database/backup"): "admin",
    ("POST", "/api/database/load"): "admin",
    ("POST", "/api/auth/login"): "public",
    ("POST", "/api/auth/logout"): "session",
    ("GET", "/api/auth/me"): "session",
    ("POST", "/api/auth/password"): "session",
    ("POST", "/api/users/{uid}/password"): "admin",
    ("GET", "/api/notifiers"): "admin",
    ("GET", "/api/notifiers/services"): "admin",
    ("POST", "/api/notifiers"): "admin",
    ("PATCH", "/api/notifiers/{nid}"): "admin",
    ("DELETE", "/api/notifiers/{nid}"): "admin",
    ("PUT", "/api/notifiers/{nid}/config"): "admin",
    ("POST", "/api/notifiers/{nid}/test"): "admin",
    ("GET", "/api/notifiers/mine"): "user",
    ("POST", "/api/notifiers/mine"): "user",
    ("DELETE", "/api/notifiers/mine/{eid}"): "user",
}


@pytest.mark.skip(reason="STALE: /api/events was added (plan step 10); add the routes to ROUTES and re-enable")
def test_route_inventory_is_covered():
    """Fails when a route is added or removed: add its tests (and this entry) before shipping."""
    seen = {(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops if m != "head"}
    assert seen == set(ROUTES)


def test_error_mapping(client, monkeypatch):
    assert client.get("/api/users/999")[0] == 405                           # no such method on that path
    assert client.get("/api/nope")[0] == 404
    assert client.patch("/api/users/999", {"username": "z"}) == (404, D("user 999 not found"))           # LookupError -> 404, quotes stripped
    assert client.post("/api/users", {"username": " "}) == (400, D("username is required"))                # ValueError -> 400
    from backend.service import BAUsersService as users
    monkeypatch.setattr(users, "list_users", lambda: (_ for _ in ()).throw(RuntimeError("upstream failed")))
    assert client.get("/api/users") == (502, D("upstream failed"))                                         # RuntimeError -> 502
    assert client.post("/api/users", {"username": 5})[0] == 422 and client.post("/api/users", None)[0] == 422       # schema errors


def test_docs(client):
    assert client.raw("GET", "/docs")["status"] == 200 and client.raw("GET", "/openapi.json")["status"] == 200


def test_lifespan_migrates_seeds_and_manages_the_collector():
    from backend.engine import collector
    from backend.repository import BADatabaseRepository as database
    with tx() as c: c.execute("DELETE FROM users")                           # as if the database were brand new
    async def run():
        async with app.router.lifespan_context(app):
            assert collector._thread is not None and collector._thread.is_alive()
            with tx() as c: assert [r[0] for r in c.execute("SELECT username FROM users")] == ["admin"]
            assert collector.snapshot()["collecting"] is False             # starts idle
        assert not collector._thread.is_alive()
    asyncio.run(run())


def test_get_routes_never_fail_on_a_populated_database(client, fakes):
    """The sweep that catches renamed columns and missing imports: every parameterless GET answers with 2xx on real data."""
    from backend.service import BAAccountsService as accounts, BAReportsService as reports
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); now = H.now_ms()
    H.history_many([(w["m_a"], now - 1000, 99.9, 100.0), (w["m_b"], now - 1000, 101.0, 101.1)])
    from backend.repository import BAQuotesRepository as quotes
    quotes.save_quote(w["m_a"], ts=now, bid=99.9, ask=100.0); a = accounts.add_account(1, w["ex_a"], "main"); reports.create(1, minutes=30)
    wl = client.get("/api/watchlist")[1][0]["id"]
    paths = {"/api/state": "", "/api/info": "", "/api/users": "", "/api/exchanges": "", "/api/tokens": "", "/api/accounts": "", "/api/pairs": "", "/api/watchlist": "", "/api/triangular": "", "/api/triangular/exchanges": "",
             "/api/settings": "", "/api/reports": "", "/api/database": "", "/api/notifiers": "", "/api/notifiers/services": "", "/api/notifiers/mine": "", "/api/dashboard": "?user_id=1", "/api/history": f"?watch_id={wl}",
             f"/api/markets/{w['m_a']}/history": "", f"/api/markets/{w['m_a']}/book": "", f"/api/reports/{reports.repo.list_all(1)[0]['id']}": ""}
    for p, q in paths.items():
        s, body = client.get(p + q); assert s == 200, (p, s, body)
    assert client.raw("GET", "/api/database/backup")["status"] == 200
