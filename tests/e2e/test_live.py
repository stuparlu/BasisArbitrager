"""The live connection through the real nginx: refusals, snapshots, pushes, errors and logout."""
import json, time

import pytest
from websockets.exceptions import ConnectionClosed

from conftest import BASE, recv_until


def closed_code(open_ws):
    try:
        with open_ws() as ws:
            ws.recv(timeout=10); ws.recv(timeout=10)
    except ConnectionClosed as e:
        return e.rcvd.code if e.rcvd else None
    return "stayed open"


def send(ws, **m): ws.send(json.dumps(m))


def test_refusals(stack):
    assert closed_code(lambda: stack.ws(cookie="")) == 4401                          # no session cookie
    assert closed_code(lambda: stack.ws(origin="http://evil.example")) == 4403       # another site's page


def test_snapshots_pushes_and_errors(stack):
    with stack.ws() as ws:
        assert json.loads(ws.recv(timeout=10))["op"] == "ready"
        for t in ("state", "dashboard", "changed"): send(ws, op="sub", topic=t)
        st = recv_until(ws, lambda m: m["op"] == "state"); assert "collecting" in st and "now" in st and "scheduler" in st
        assert recv_until(ws, lambda m: m["op"] == "dashboard")["user_id"] == stack.uid
        send(ws, op="ping"); recv_until(ws, lambda m: m["op"] == "pong")
        send(ws, op="sub", topic="dashboard", user_id="x"); assert "whole number" in recv_until(ws, lambda m: m["op"] == "error")["message"]
        name = f"e2e-tmp-{int(time.time())}"
        r = stack.call("post", "users", json={"username": name}); assert r.status_code == 200
        try: assert recv_until(ws, lambda m: m["op"] == "changed")["what"] == "users"        # a write by anybody reaches every open tab
        finally: stack.call("delete", f"users/{r.json()['id']}")


def test_logout_closes_the_socket(stack):
    import requests
    other = requests.Session(); other.post(f"{BASE}/api/auth/login", json={"login": stack.name, "password": stack.pw}).raise_for_status()
    with stack.ws(cookie="th_session=" + other.cookies["th_session"]) as ws:
        assert json.loads(ws.recv(timeout=10))["op"] == "ready"
        other.post(f"{BASE}/api/auth/logout")
        with pytest.raises(ConnectionClosed) as e: ws.recv(timeout=10)
        assert e.value.rcvd.code == 4401


def test_the_collector_fetches_over_rest_only(stack):
    """Every watched market is fetched over REST: quotes move between cycles, NO market errors, and no quote is older than a few cycles (a read model
    that forgot `api_base`/the DEX tokens made every fetch fail while old quotes stayed on the page)."""
    if not stack.get("watchlist"): pytest.skip("nothing on a watchlist: no market to fetch")
    stack.call("post", "collector", json={"collecting": True}); stack.call("patch", "settings", json={"values": {"collector.interval_s": 5}})
    with stack.ws() as ws:
        recv_until(ws, lambda m: m["op"] == "ready")
        send(ws, op="sub", topic="state"); send(ws, op="sub", topic="dashboard")
        base = recv_until(ws, lambda m: m["op"] == "state")
        assert "feeds" not in base and "streaming" not in base["scheduler"]
        seen, last, t0 = [], None, time.time()
        while time.time() - t0 < 10:
            try: m = recv_until(ws, lambda m: m["op"] == "dashboard", 3)
            except TimeoutError: break
            seen.append([(x["bid"], x["ask"]) for w in m["watches"] for x in w["markets"]]); last = m
        assert len(seen) >= 2, f"dashboard pushes while collecting: {len(seen)} in 10 s (collector interval 5 s)"
        quotes = [x for w in last["watches"] for x in w["markets"]]
        assert quotes and all(x["source"] == "rest" for x in quotes), "every quote comes from the collector's REST fetch"
        before = stack.get("state")["runs"]
        st = recv_until(ws, lambda m: m["op"] == "state" and m["runs"] > before, 40)
        assert not st["errors"], f"no market fails to fetch: {st['errors']}"
        assert "streamed" not in st
        assert st["scheduler"]["never_fetched"] == 0, f"every watched market has a quote: {st['scheduler']}"
        ages = [x["now"] - x["fetched_at"] for w in last["watches"] for x in w["markets"] if x.get("fetched_at")]
        assert ages and max(ages) < 30_000, f"no quote older than a few cycles (interval 5 s): ages {ages} ms"

