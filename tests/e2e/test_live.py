"""The live connection and the exchange feeds through the real nginx and the real exchanges (Bybit, Binance public streams)."""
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
        st = recv_until(ws, lambda m: m["op"] == "state"); assert "collecting" in st and "now" in st and "feeds" in st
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


def feed(m, n): return m["feeds"]["exchanges"].get(n, {})


def test_feeds_end_to_end(stack):
    exchanges = {e["name"]: e for e in stack.get("exchanges") if e["streamable"]}
    if not exchanges: pytest.skip("no exchange of this stack can stream")
    if not stack.get("watchlist"): pytest.skip("nothing on a watchlist: no market to stream")
    stack.feeds_off()                                                        # the stack may be running its own feeds: start from 'every feed off' (restored at the end)
    stack.call("post", "collector", json={"collecting": True}); stack.call("patch", "settings", json={"values": {"collector.interval_s": 5}})
    with stack.ws() as ws:
        recv_until(ws, lambda m: m["op"] == "ready")
        send(ws, op="sub", topic="state"); send(ws, op="sub", topic="dashboard")
        base = recv_until(ws, lambda m: m["op"] == "state")
        assert base["feeds"]["enabled"] is False and all(feed(base, n)["state"] == "off" for n in exchanges), "defaults: every feed off"
        # ---- on: exchange switches first (nothing streams yet), then the master switch
        for e in exchanges.values(): assert stack.call("patch", f"exchanges/{e['id']}", json={"stream_enabled": True}).status_code == 200
        stack.call("post", "feeds", json={"enabled": True})
        st = recv_until(ws, lambda m: m["op"] == "state" and all(feed(m, n).get("state") in ("live", "idle") for n in exchanges) and any(feed(m, n).get("state") == "live" for n in exchanges), 40)
        live = {n: feed(st, n) for n in exchanges if feed(st, n)["state"] == "live"}
        assert live, "at least one exchange streams"
        st = recv_until(ws, lambda m: m["op"] == "state" and all(feed(m, n)["streaming"] == feed(m, n)["markets"] for n in live), 40)
        total = sum(feed(st, n)["markets"] for n in live)
        # ---- the dashboard moves between collector cycles
        seen, t0 = [], time.time()
        while time.time() - t0 < 10:
            try: m = recv_until(ws, lambda m: m["op"] == "dashboard", 3)
            except TimeoutError: break
            seen.append([(x["bid"], x["ask"]) for w in m["watches"] for x in w["markets"]]); last = m
        assert len(seen) >= 8, f"dashboard pushes while streaming: {len(seen)} in 10 s (collector interval 5 s)"
        assert len({json.dumps(s) for s in seen}) >= 2, "prices change"
        ages = [last["now"] - x["fetched_at"] for w in last["watches"] for x in w["markets"] if x["exchange"] in live]
        assert ages and max(ages) < 20000, f"streamed quotes are fresh: ages {ages} ms"
        # ---- the collector takes the streams and still stores history
        before = stack.get("state")["runs"]
        st = recv_until(ws, lambda m: m["op"] == "state" and m["runs"] > before and m.get("streamed", 0) >= total, 40)
        assert not st["errors"] and st["streamed"] >= total
        # ---- the per-exchange limits are settings
        name = next(n for n in live if feed(st, n)["markets"] >= 2) if any(feed(st, n)["markets"] >= 2 for n in live) else None
        if name:
            stack.call("patch", "settings", json={"values": {f"feed.{name}.max_markets": 1}})
            st = recv_until(ws, lambda m: m["op"] == "state" and feed(m, name).get("capped", 0) >= 1 and feed(m, name).get("streaming") == 1, 30)
            stack.call("delete", f"settings/feed.{name}.max_markets")
            stack.call("patch", "settings", json={"values": {f"feed.{name}.max_streams": 1}})
            recv_until(ws, lambda m: m["op"] == "state" and len(feed(m, name).get("connections", [])) >= 2 and feed(m, name).get("streaming") == feed(m, name).get("markets"), 40)
            stack.call("delete", f"settings/feed.{name}.max_streams")
            recv_until(ws, lambda m: m["op"] == "state" and len(feed(m, name).get("connections", [])) == 1 and feed(m, name).get("streaming") == feed(m, name).get("markets"), 40)
        # ---- one exchange off closes only its connections
        first, rest = next(iter(live)), [n for n in live][1:]
        stack.call("patch", f"exchanges/{exchanges[first]['id']}", json={"stream_enabled": False})
        st = recv_until(ws, lambda m: m["op"] == "state" and feed(m, first).get("state") == "off", 20)
        assert feed(st, first)["connections"] == [] and all(feed(st, n)["state"] == "live" for n in rest)
        stack.call("patch", f"exchanges/{exchanges[first]['id']}", json={"stream_enabled": True})
        recv_until(ws, lambda m: m["op"] == "state" and feed(m, first).get("state") == "live", 40)
        # ---- master switch off closes everything and the collector is back on REST
        stack.call("post", "feeds", json={"enabled": False})
        st = recv_until(ws, lambda m: m["op"] == "state" and all(feed(m, n).get("state") == "off" for n in exchanges), 20)
        assert st["feeds"]["enabled"] is False and all(feed(st, n)["connections"] == [] for n in exchanges)
        before = st["runs"]
        st = recv_until(ws, lambda m: m["op"] == "state" and m["runs"] > before and m.get("streamed") == 0, 40)
        assert not st["errors"]


def test_live_book_streams_and_closes_when_nobody_watches(stack):
    """Live market book over the exchange websocket: source=stream with a moving ts, a deeper request over REST, and the stream closes after the last viewer."""
    exchanges = {e["name"]: e for e in stack.get("exchanges") if e["streamable"]}
    found = next(((x["id"], x["exchange"]) for p in stack.get("pairs") for x in p["markets"] if x["exchange"] in exchanges and x["market_type"] == "spot"), None)
    if not found: pytest.skip("no spot market of a streamable exchange")
    mid, name = found
    stack.call("patch", "settings", json={"values": {"feed.enabled": True, "feed.book_idle_s": 5, "book.max_depth": 100}})
    stack.call("patch", f"exchanges/{exchanges[name]['id']}", json={"stream_enabled": True})
    with stack.ws() as ws:
        recv_until(ws, lambda m: m["op"] == "ready"); send(ws, op="sub", topic="book", market_id=mid, depth=10)
        streamed = recv_until(ws, lambda m: m["op"] == "book" and m.get("source") == "stream", 40)
        assert streamed["kind"] == "orderbook" and len(streamed["bids"]) == 10 and streamed["summary"]["bid"] == streamed["bids"][0][0]
        later = recv_until(ws, lambda m: m["op"] == "book" and m.get("ts", 0) > streamed["ts"], 20)
        assert later["source"] == "stream"                                                    # pushed again from memory, no REST in between
        send(ws, op="sub", topic="state"); st = recv_until(ws, lambda m: m["op"] == "state"); assert feed(st, name)["books"] == 1
        send(ws, op="sub", topic="book", market_id=mid, depth=60)                            # deeper than the stream (50 / 20): answered over REST
        assert recv_until(ws, lambda m: m["op"] == "book" and m.get("depth") == 60, 20).get("source") != "stream"
        send(ws, op="unsub", topic="book", market_id=mid, depth=10); send(ws, op="unsub", topic="book", market_id=mid, depth=60)
    deadline = time.time() + 30
    while time.time() < deadline and stack.get("state")["feeds"]["exchanges"][name]["books"] != 0: time.sleep(1)
    assert stack.get("state")["feeds"]["exchanges"][name]["books"] == 0, "the stream closes feed.book_idle_s after the last viewer"
