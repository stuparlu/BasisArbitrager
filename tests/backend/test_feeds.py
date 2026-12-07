"""Exchange websocket feeds (phase 2): the venue protocols, the plan (what streams and what stays on REST), the connection supervisor with a fake
connector (no sockets, no network), the collector and the dashboard using streamed quotes, and the switches (setting, per exchange, API).
The recorded messages are real ones captured from Bybit (orderbook.1) and Binance (bookTicker)."""
import asyncio, json

import pytest

from backend.engine import collector, exchanges as adapters, feeds as feeds_module
from backend.engine.feeds import Feeds as _Feeds
from backend.entity import BY_KEY
from backend.repository import exchanges as exchanges_repo, quotes as quotes_repo, settings as settings_repo
from backend.service import dashboard
from . import helpers as H

BYBIT_SPOT = '{"topic":"orderbook.1.BTCUSDT","ts":1796502355521,"type":"snapshot","data":{"s":"BTCUSDT","b":[["43418.4","0.280453"]],"a":[["43418.5","0.121688"]],"u":9521310,"seq":120258785467},"cts":1796502355518}'
BYBIT_LINEAR = '{"topic":"orderbook.1.BTCPERP","ts":1796502357166,"type":"snapshot","data":{"s":"BTCPERP","b":[["43388.7","0.014"]],"a":[["43388.8","0.8"]],"u":50595570,"seq":863714776082},"cts":1796502357164}'
BYBIT_ACK = '{"success":true,"ret_msg":"subscribe","conn_id":"dbqr6cc822u8ekjnsvd0-58nzn","op":"subscribe"}'
BYBIT_PONG = '{"success":true,"ret_msg":"pong","conn_id":"x","op":"ping"}'
BINANCE = '{"u":104634229376,"s":"BTCUSDT","b":"43402.11000000","B":"0.25122000","a":"43402.12000000","A":"0.35620000"}'
BINANCE_ACK = '{"result":null,"id":1}'


class Feeds(_Feeds):
    """Feeds whose watched markets are always the CURRENT watchlist: in production the scheduler pushes them (Feeds.set_watched), here the tests change the
    database between plans and expect the next plan to see it. set_watched itself is tested in test_set_watched_replans_only_on_a_change."""
    @property
    def _watched(self): return quotes_repo.watched_markets()
    @_watched.setter
    def _watched(self, value): pass


# ---- venue protocols
def test_bybit_parses_a_book_push_and_ignores_everything_else():
    a = adapters.get("bybit")
    assert a.stream_parse(BYBIT_SPOT) == [("orderbook.1.BTCUSDT", dict(bid=43418.4, ask=43418.5, price=pytest.approx(43418.45), bid_depth=0.280453, ask_depth=0.121688))]
    assert a.stream_parse(BYBIT_LINEAR)[0][1]["bid"] == 43388.7
    for junk in (BYBIT_ACK, BYBIT_PONG, "not json", "[]", "null", '{"topic":"orderbook.1.X","data":{"b":[],"a":[["1","1"]]}}', '{"topic":"orderbook.1.X","data":{"b":[["1","1"]]}}',
                 '{"topic":"orderbook.1.X","data":{"b":[["x","1"]],"a":[["2","1"]]}}', '{"topic":"tickers.X","data":{}}'):
        assert a.stream_parse(junk) == [], junk


def test_binance_parses_a_book_ticker_and_ignores_acks():
    a = adapters.get("binance")
    assert a.stream_parse(BINANCE) == [("btcusdt@bookTicker", dict(bid=43402.11, ask=43402.12, price=pytest.approx(43402.115), bid_depth=0.25122, ask_depth=0.3562))]
    for junk in (BINANCE_ACK, "not json", "[]", '{"s":"X"}', '{"s":"X","b":"a","a":"1","B":"1","A":"1"}'):
        assert a.stream_parse(junk) == [], junk


def test_topics_groups_and_urls():
    by, bn = adapters.get("bybit"), adapters.get("binance")
    spot, perp = dict(market_type="spot", market_symbol="BTCUSDT"), dict(market_type="perp", market_symbol="BTCPERP")
    assert (by.stream_group(spot), by.stream_group(perp)) == ("spot", "linear") and by.stream_topic(perp) == "orderbook.1.BTCPERP"
    assert by.stream_url("linear") == "wss://stream.bybit.com/v5/public/linear" and by.stream_url("spot").endswith("/public/spot")
    assert bn.stream_group(spot) == "spot" and bn.stream_group(perp) is None and bn.stream_topic(spot) == "btcusdt@bookTicker" and bn.stream_url("spot") == "wss://stream.binance.com:9443/ws"
    assert json.loads(by.stream_ping()) == {"op": "ping"} and bn.stream_ping() is None and adapters.get("jupiter").streamable is False


def test_subscribe_messages_follow_the_batch_setting():
    by, bn = adapters.get("bybit"), adapters.get("binance")
    topics = [f"orderbook.1.S{i}" for i in range(25)]
    msgs = [json.loads(m) for m in by.stream_subscribe(topics)]
    assert [len(m["args"]) for m in msgs] == [10, 10, 5] and {m["op"] for m in msgs} == {"subscribe"}            # Bybit spot: 10 args per request (a setting)
    assert json.loads(by.stream_subscribe(["a"], subscribe=False)[0])["op"] == "unsubscribe"
    settings_repo.set_many({"feed.bybit.subscribe_batch": 4, "feed.binance.subscribe_batch": 2})
    assert [len(json.loads(m)["args"]) for m in by.stream_subscribe(topics)] == [4] * 6 + [1]
    b = [json.loads(m) for m in bn.stream_subscribe([f"s{i}@bookTicker" for i in range(5)])]
    assert [len(m["params"]) for m in b] == [2, 2, 1] and len({m["id"] for m in b}) == 3 and b[0]["method"] == "SUBSCRIBE"
    assert json.loads(bn.stream_subscribe(["a"], False)[0])["method"] == "UNSUBSCRIBE"


def test_every_streaming_adapter_has_its_limits_as_settings():
    for a in adapters.ADAPTERS.values():
        if a.streamable: assert all(f"feed.{a.name}.{k}" in BY_KEY for k in ("max_streams", "subscribe_batch", "pause_s", "ping_s", "max_age_s", "max_markets", "max_books")), a.name
    for k in ("feed.enabled", "feed.book_idle_s", "feed.stale_s", "feed.reconnect_min_s", "feed.reconnect_max_s", "ws.push_hz"): assert k in BY_KEY
    assert settings_repo.value("feed.enabled") is False and settings_repo.value("feed.bybit.max_streams") == 500 and settings_repo.value("feed.binance.max_age_s") == 86000


# ---- fake connector (no sockets)
class FakeWS:
    def __init__(self): self.sent, self.q, self.closed = [], asyncio.Queue(), False
    async def send(self, m): self.sent.append(json.loads(m))
    def __aiter__(self): return self
    async def __anext__(self):
        m = await self.q.get()
        if m is None: raise StopAsyncIteration
        return m
    def say(self, text): self.q.put_nowait(text)
    def drop(self): self.q.put_nowait(None)


class FakeConnector:
    def __init__(self): self.opened, self.fail = [], 0
    def __call__(self, url, **kw): return _Ctx(self, url, kw)
class _Ctx:
    def __init__(self, c, url, kw): self.c, self.url, self.kw = c, url, kw
    async def __aenter__(self):
        if self.c.fail: self.c.fail -= 1; raise ConnectionRefusedError("refused")
        self.ws = FakeWS(); self.c.opened.append((self.url, self.kw, self.ws)); return self.ws
    async def __aexit__(self, *a): self.ws.closed = True


async def until(pred, t=3.0):
    for _ in range(int(t / 0.01)):
        if pred(): return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not reached")


def stream_world(fakes, enable=True):
    """Bybit with a spot and a perp market on one watchlist row, feeds and collector on, pauses and reconnect waits short."""
    ex = H.exchange("bybit")
    p = H.pair("BTC", "USDT", [(ex.id, "spot", "BTCUSDT", 10.0), (ex.id, "perp", "BTCPERP", 5.5)])
    H.watch(p.id, [ex.id])
    if enable: exchanges_repo.update(ex.id, stream_enabled=True)
    settings_repo.set_many({"feed.enabled": True, "collector.enabled": True, "feed.bybit.pause_s": 0.0, "feed.reconnect_min_s": 0.1})
    return dict(ex=ex.id, pair=p.id, spot=p.markets[0].id, perp=p.markets[1].id)


def run(coro): return asyncio.run(coro)


async def stop_all(f):
    for c in list(f.conns.values()): await c.stop()


# ---- the plan: what streams and what stays on REST
def test_plan_requires_every_switch(fakes):
    w = stream_world(fakes); f = Feeds()
    plan, info = f._plan()
    assert sorted(plan) == [("bybit", "linear", 0), ("bybit", "spot", 0)] and plan[("bybit", "spot", 0)] == {"orderbook.1.BTCUSDT": [w["spot"]]}
    assert info["bybit"] == dict(supported=True, active=True, enabled=True, markets=2, capped=0, reason="")
    for off in ({"feed.enabled": False}, {"collector.enabled": False}):
        settings_repo.set_many(off); assert f._plan()[0] == {}, off; settings_repo.set_many({k: True for k in off})
    exchanges_repo.update(w["ex"], stream_enabled=False); plan, info = f._plan(); assert plan == {} and info["bybit"]["active"] is False and info["bybit"]["enabled"] is False
    exchanges_repo.update(w["ex"], stream_enabled=True, enabled=False); assert f._plan()[0] == {}                       # a disabled exchange never streams


def test_plan_leaves_unsupported_exchanges_and_unwatched_markets_on_rest(fakes):
    w = stream_world(fakes); f = Feeds()
    jup = H.exchange("jupiter", "dex"); H.pair("SOL", "USDC", [(jup.id, "dex", "So11111111111111111111111111111111111111112", 0.0)])
    H.watch(2, [jup.id]); exchanges_repo.update(jup.id, stream_enabled=True)                                        # the row says on, the adapter cannot
    other = H.pair("ETH", "USDT", [(w["ex"], "spot", "ETHUSDT", 10.0)])                                              # a pair nobody watches
    plan, info = f._plan()
    assert sorted(plan) == [("bybit", "linear", 0), ("bybit", "spot", 0)] and info["jupiter"]["supported"] is False and "orderbook.1.ETHUSDT" not in str(plan)


def test_plan_applies_the_market_cap_and_splits_connections_by_the_stream_limit(fakes):
    w = stream_world(fakes); f = Feeds()
    p2 = H.pair("ETH", "USDT", [(w["ex"], "spot", "ETHUSDT", 10.0)]); H.watch(p2.id, [w["ex"]])
    p3 = H.pair("SOL", "USDT", [(w["ex"], "spot", "SOLUSDT", 10.0)]); H.watch(p3.id, [w["ex"]])
    settings_repo.set_many({"feed.bybit.max_markets": 3})                                                             # market ids 1..4 are on the row: the lowest three stream
    plan, info = f._plan()
    assert sum(len(t) for t in plan.values()) == 3 and info["bybit"]["markets"] == 3 and info["bybit"]["capped"] == 1
    assert [m for t in plan.values() for ids in t.values() for m in ids] == [w["spot"], w["perp"], p2.markets[0].id] or sorted(m for t in plan.values() for ids in t.values() for m in ids) == [w["spot"], w["perp"], p2.markets[0].id]
    settings_repo.set_many({"feed.bybit.max_markets": 0}); assert f._plan()[0] == {}                                  # 0 = nothing streams
    settings_repo.set_many({"feed.bybit.max_markets": 200, "feed.bybit.max_streams": 1})
    plan, _ = f._plan(); assert sorted(plan) == [("bybit", "linear", 0), ("bybit", "spot", 0), ("bybit", "spot", 1), ("bybit", "spot", 2)]      # one topic per connection


# ---- the supervisor
def test_thedefault_connector_verifies_tls_with_the_certifi_bundle(monkeypatch):
    """The backend image has no system CA store (found on the real stack: every wss connection failed CERTIFICATE_VERIFY_FAILED), so the context must come from certifi."""
    import ssl, certifi, websockets.asyncio.client as wc
    seen = {}
    monkeypatch.setattr(wc, "connect", lambda url, **kw: seen.update(url=url, **kw) or "conn")
    assert feeds_module_connector()("wss://stream.bybit.com/v5/public/spot", ping_interval=None) == "conn"
    ctx = seen["ssl"]; assert isinstance(ctx, ssl.SSLContext) and ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert certifi.where() and ctx.cert_store_stats()["x509_ca"] > 50 and seen["ping_interval"] is None


def feeds_module_connector():
    from backend.engine.feeds import default_connector
    return default_connector


def test_feed_connects_subscribes_and_serves_quotes(fakes):
    w = stream_world(fakes); fc = FakeConnector(); f = Feeds(connector=fc)
    async def go():
        await f._reconcile()
        await until(lambda: len(fc.opened) == 2 and all(o[2].sent for o in fc.opened))
        urls = {o[0]: o for o in fc.opened}
        assert set(urls) == {"wss://stream.bybit.com/v5/public/spot", "wss://stream.bybit.com/v5/public/linear"}
        assert all(o[1]["ping_interval"] is None for o in fc.opened)                                                  # Bybit pings at the application level
        assert urls["wss://stream.bybit.com/v5/public/spot"][2].sent == [{"op": "subscribe", "args": ["orderbook.1.BTCUSDT"]}]
        assert f.quote(w["spot"]) is None                                                                             # connected, but no value yet: REST
        urls["wss://stream.bybit.com/v5/public/spot"][2].say(BYBIT_ACK); urls["wss://stream.bybit.com/v5/public/spot"][2].say(BYBIT_SPOT)
        urls["wss://stream.bybit.com/v5/public/linear"][2].say(BYBIT_LINEAR)
        await until(lambda: f.quote(w["spot"]) and f.quote(w["perp"]))
        assert f.quote(w["spot"])["bid"] == 43418.4 and f.quote(w["perp"])["ask"] == 43388.8 and f.dirty
        st = f.status()["exchanges"]["bybit"]; assert st["state"] == "live" and st["streaming"] == 2 and st["markets"] == 2 and len(st["connections"]) == 2
        await stop_all(f)
    run(go())


def test_a_quote_is_stale_after_feed_stale_s_and_after_the_connection_drops(fakes, monkeypatch):
    w = stream_world(fakes); fc = FakeConnector(); f = Feeds(connector=fc)
    async def go():
        await f._reconcile(); await until(lambda: len(fc.opened) == 2 and all(o[2].sent for o in fc.opened))
        for o in fc.opened: o[2].say(BYBIT_SPOT if "spot" in o[0] else BYBIT_LINEAR)
        await until(lambda: f.quote(w["spot"]) and f.quote(w["perp"]))
        real = settings_repo.value; monkeypatch.setattr(settings_repo, "value", lambda k: 0 if k == "feed.stale_s" else real(k))
        await asyncio.sleep(0.05); assert f.quote(w["spot"]) is None and f.status()["exchanges"]["bybit"]["state"] == "stale"        # quiet market: REST takes over
        monkeypatch.setattr(settings_repo, "value", real)
        assert f.quote(w["spot"]) is not None
        spot = next(o for o in fc.opened if "spot" in o[0]); spot[2].drop()                                           # the venue closes the connection
        await until(lambda: f.conns[("bybit", "spot", 0)].state != "live"); assert f.quote(w["spot"]) is None and f.quote(w["perp"]) is not None
        await stop_all(f)
    run(go())


def test_reconnects_with_backoff_and_resubscribes(fakes):
    w = stream_world(fakes); fc = FakeConnector(); fc.fail = 2; f = Feeds(connector=fc)
    spot_url = "wss://stream.bybit.com/v5/public/spot"
    async def go():
        await f._reconcile()
        await until(lambda: len(fc.opened) == 2 and all(o[2].sent for o in fc.opened), 5)                              # the first two attempts were refused, then both groups connected
        assert sum(c.reconnects for c in f.conns.values()) >= 2
        old = next(o for o in fc.opened if o[0] == spot_url); old[2].drop()
        await until(lambda: len([o for o in fc.opened if o[0] == spot_url and o[2].sent]) == 2, 5)
        new = [o for o in fc.opened if o[0] == spot_url][-1][2]
        assert new is not old[2] and new.sent == [{"op": "subscribe", "args": ["orderbook.1.BTCUSDT"]}]                  # a new connection subscribes everything again
        await stop_all(f)
    run(go())


def test_changes_send_only_the_difference_and_switches_close_connections(fakes):
    w = stream_world(fakes); fc = FakeConnector(); f = Feeds(connector=fc)
    async def go():
        await f._reconcile(); await until(lambda: len(fc.opened) == 2 and all(o[2].sent for o in fc.opened))
        spot = next(o[2] for o in fc.opened if "spot" in o[0]); n = len(spot.sent)
        p2 = H.pair("ETH", "USDT", [(w["ex"], "spot", "ETHUSDT", 10.0)]); H.watch(p2.id, [w["ex"]])
        await f._reconcile(); await until(lambda: len(spot.sent) == n + 1)
        assert spot.sent[-1] == {"op": "subscribe", "args": ["orderbook.1.ETHUSDT"]} and len(fc.opened) == 2             # only the new topic, no reconnect
        spot.say(BYBIT_SPOT.replace("BTCUSDT", "ETHUSDT")); await until(lambda: f.quote(p2.markets[0].id))
        from backend.repository import watchlist, pairs
        pairs.delete(p2.id); await f._reconcile(); await until(lambda: len(spot.sent) == n + 2)
        assert spot.sent[-1] == {"op": "unsubscribe", "args": ["orderbook.1.ETHUSDT"]} and f.quote(p2.markets[0].id) is None
        f.dirty = False; settings_repo.set_many({"feed.enabled": False}); await f._reconcile()                         # master switch off: everything closes
        await until(lambda: all(o[2].closed for o in fc.opened)); assert f.conns == {} and f.quote(w["spot"]) is None
        st = f.status()["exchanges"]["bybit"]; assert st["state"] == "off" and st["connections"] == [] and f.dirty is True      # no "off" with live connections, and the browsers are told
        settings_repo.set_many({"feed.enabled": True}); exchanges_repo.update(w["ex"], stream_enabled=False); await f._reconcile(); assert f.conns == {}   # exchange switch off
        await stop_all(f)
    run(go())


def test_a_connection_is_recycled_before_the_venues_maximum_age(fakes, monkeypatch):
    w = stream_world(fakes); fc = FakeConnector(); f = Feeds(connector=fc)
    real = settings_repo.value; monkeypatch.setattr(settings_repo, "value", lambda k: 1 if k == "feed.bybit.max_age_s" else real(k))
    async def go():
        await f._reconcile(); await until(lambda: len(fc.opened) >= 4, 6)                                              # two groups, each reopened once a second
        assert fc.opened[0][2].closed and all(c.error is None for c in f.conns.values())
        await stop_all(f)
    run(go())


def test_ping_is_sent_for_bybit_only(fakes, monkeypatch):
    w = stream_world(fakes); fc = FakeConnector(); f = Feeds(connector=fc)
    real = settings_repo.value; monkeypatch.setattr(settings_repo, "value", lambda k: 0.05 if k == "feed.bybit.ping_s" else real(k))
    async def go():
        await f._reconcile(); await until(lambda: any({"op": "ping"} in o[2].sent for o in fc.opened)); await stop_all(f)
    run(go())


def test_binance_uses_websocket_ping_frames(fakes):
    ex = H.exchange("binance"); p = H.pair("BTC", "USDT", [(ex.id, "spot", "BTCUSDT", 10.0)]); H.watch(p.id, [ex.id]); exchanges_repo.update(ex.id, stream_enabled=True)
    settings_repo.set_many({"feed.enabled": True, "collector.enabled": True, "feed.binance.pause_s": 0.0}); fc = FakeConnector(); f = Feeds(connector=fc)
    async def go():
        await f._reconcile(); await until(lambda: fc.opened and fc.opened[0][2].sent)
        url, kw, ws = fc.opened[0]; assert url == "wss://stream.binance.com:9443/ws" and kw["ping_interval"] == 20
        assert ws.sent[0]["method"] == "SUBSCRIBE" and ws.sent[0]["params"] == ["btcusdt@bookTicker"]
        ws.say(BINANCE_ACK); ws.say(BINANCE); await until(lambda: f.quote(p.markets[0].id)); assert f.quote(p.markets[0].id)["ask_depth"] == 0.3562
        await stop_all(f)
    run(go())


# ---- the collector and the dashboard use streamed quotes
def test_collector_skips_rest_for_streamed_markets_and_still_stores_history(fakes, monkeypatch):
    monkeypatch.setattr(collector, "state", dict(runs=0, last_run_ms=None, took_s=None)); monkeypatch.setattr(collector, "errors", {})          # the collector is a singleton: leave its counters as found
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]])
    fakes["bybit"].quotes["BTCUSDT"] = dict(bid=1.0, ask=2.0, price=1.5); fakes["binance"].quotes["BTCUSDT"] = dict(bid=100.0, ask=101.0, price=100.5)
    live = {w["m_a"]: dict(bid=99.0, ask=99.5, price=99.25, bid_depth=3.0, ask_depth=4.0, ts=123)}
    monkeypatch.setattr(feeds_module, "quote", lambda mid: live.get(mid))
    collector.run_cycle()
    assert fakes["bybit"].calls == [] and [c[0] for c in fakes["binance"].calls] == ["fetch"]                            # streamed market: no REST call
    from backend.repository import quotes
    rows = {r["pair_market_id"]: r for r in quotes.markets_with_quotes(w["pair"]) and [dict(pair_market_id=m["id"], **m) for m in quotes.markets_with_quotes(w["pair"])]}
    assert rows[w["m_a"]]["bid"] == 99.0 and rows[w["m_a"]]["bid_depth"] == 3.0 and rows[w["m_b"]]["bid"] == 100.0
    from backend.db import tx
    with tx() as c: assert c.execute("SELECT COUNT(*) FROM quote_history WHERE pair_market_id=?", (w["m_a"],)).fetchone()[0] == 1       # history is still one sample per cycle
    s = collector.snapshot(); assert s["streamed"] == 1 and s["markets"] == 2 and "feeds" in s
    live.clear(); fakes["bybit"].quotes["BTCUSDT"] = dict(bid=1.0, ask=2.0, price=1.5); collector.run_cycle(); assert [c[0] for c in fakes["bybit"].calls] == ["fetch"]      # stale feed: REST again


def test_dashboard_shows_the_streamed_quote_between_cycles(fakes, monkeypatch):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]])
    from backend.repository import quotes
    quotes.save_quote(w["m_a"], bid=10.0, ask=11.0, price=10.5, ts=1000); quotes.save_quote(w["m_b"], bid=20.0, ask=21.0, price=20.5, ts=1000)
    live = {w["m_a"]: dict(bid=30.0, ask=31.0, price=30.5, bid_depth=1.0, ask_depth=2.0, ts=4242)}
    monkeypatch.setattr(feeds_module, "quote", lambda mid: live.get(mid))
    ms = {m["id"]: m for m in dashboard.watch_view(1)[0]["markets"]}
    assert (ms[w["m_a"]]["bid"], ms[w["m_a"]]["fetched_at"], ms[w["m_a"]]["ask_depth"]) == (30.0, 4242, 2.0) and ms[w["m_b"]]["bid"] == 20.0 and ms[w["m_a"]]["source"] == "ws" and ms[w["m_b"]]["source"] == "rest"
    live.clear(); back = {m["id"]: m for m in dashboard.watch_view(1)[0]["markets"]}; assert back[w["m_a"]]["bid"] == 10.0 and back[w["m_a"]]["source"] == "rest"       # a stream that went stale falls back to the stored (REST) value


# ---- API: per exchange switch, master switch, state
def test_exchange_stream_switch_api(client):
    by = client.post("/api/exchanges", {"name": "bybit", "kind": "cex", "api_base": "https://api.bybit.com"})[1]
    jup = client.post("/api/exchanges", {"name": "jupiter", "kind": "dex", "api_base": "https://lite-api.jup.ag", "chain": "solana"})[1]
    assert (by["stream_enabled"], by["streamable"], by["stream_state"]) == (False, True, "off") and (jup["streamable"], jup["stream_state"]) == (False, "unsupported")      # off by default
    s, r = client.patch(f"/api/exchanges/{jup['id']}", {"stream_enabled": True}); assert s == 400 and "no websocket feed" in r["detail"]
    s, r = client.patch(f"/api/exchanges/{by['id']}", {"stream_enabled": True}); assert s == 200 and r["stream_enabled"] is True
    assert [e["stream_enabled"] for e in client.get("/api/exchanges")[1]] == [True, False]
    assert client.patch(f"/api/exchanges/{by['id']}", {"stream_enabled": False})[1]["stream_enabled"] is False
    assert client.patch("/api/exchanges/999", {"stream_enabled": True})[0] == 404


def test_master_switch_api_and_state(client):
    s, st = client.get("/api/state"); assert s == 200 and st["feeds"]["enabled"] is False and st["feeds"]["exchanges"] == {}
    s, st = client.post("/api/feeds", {"enabled": True}); assert s == 200 and st["feeds"]["enabled"] is True and settings_repo.value("feed.enabled") is True
    assert client.post("/api/feeds", {"enabled": False})[1]["feeds"]["enabled"] is False
    assert client.post("/api/feeds", {})[0] == 422


def test_a_write_makes_the_feeds_replan(client, monkeypatch):
    seen = []; monkeypatch.setattr(feeds_module, "resync", lambda: seen.append(1))
    client.post("/api/feeds", {"enabled": True}); client.get("/api/state"); client.post("/api/users", {"username": " "})
    assert seen == [1]                                                                                                 # a successful write only


# ---- live order books over the exchange websocket (phase 3)
from backend.engine.exchanges.common.base import BookGap
from backend.service import books as books_service, live

def bybit_book(typ, u, b=(), a=(), sym="BTCUSDT"):
    return json.dumps({"topic": f"orderbook.50.{sym}", "type": typ, "ts": 1, "data": {"s": sym, "b": [list(x) for x in b], "a": [list(x) for x in a], "u": u, "seq": u}})


def test_bybit_book_applies_snapshot_deltas_and_removals():
    s = adapters.ADAPTERS["bybit"].book_stream(dict(market_type="spot", market_symbol="BTCUSDT"))
    assert s.url.endswith("/v5/public/spot") and json.loads(s.subscribe()[0]) == {"op": "subscribe", "args": ["orderbook.50.BTCUSDT"]} and json.loads(s.ping()) == {"op": "ping"}
    assert s.top(5) is None and s.feed(bybit_book("delta", 5, [("1", "1")])) is False                        # no book before a snapshot, a delta alone is ignored
    assert s.feed(bybit_book("snapshot", 10, [("100", "1"), ("99", "2")], [("101", "1"), ("102", "3")]))
    assert s.top(5) == ([[100.0, 1.0], [99.0, 2.0]], [[101.0, 1.0], [102.0, 3.0]]) and s.top(1) == ([[100.0, 1.0]], [[101.0, 1.0]])
    assert s.feed(bybit_book("delta", 11, [("100", "0"), ("98", "4")], [("101", "5")]))                      # size 0 removes a level, other sizes replace
    assert s.top(5) == ([[99.0, 2.0], [98.0, 4.0]], [[101.0, 5.0], [102.0, 3.0]])
    for junk in ("nope", "[]", bybit_book("delta", 12, sym="ETHUSDT"), json.dumps({"op": "pong"}), json.dumps({"topic": "orderbook.50.BTCUSDT", "data": {"u": "x"}})): assert s.feed(junk) is False, junk
    with pytest.raises(BookGap): s.feed(bybit_book("delta", 13))                                              # 12 was skipped
    s.feed(bybit_book("delta", 1, [("50", "1")]))                                                              # u == 1: the venue restarted, this is a fresh snapshot
    assert s.top(5) == ([[50.0, 1.0]], [])


def test_binance_depth_replaces_the_whole_book():
    s = adapters.ADAPTERS["binance"].book_stream(dict(market_type="spot", market_symbol="BTCUSDT"))
    assert s.url == "wss://stream.binance.com:9443/ws/btcusdt@depth20@100ms" and s.subscribe() == [] and s.ping() is None and s.depth == 20 and s.top(5) is None
    assert s.feed(json.dumps({"lastUpdateId": 1, "bids": [["100.5", "1"], ["100.4", "2"]], "asks": [["100.6", "3"]]}))
    assert s.top(1) == ([[100.5, 1.0]], [[100.6, 3.0]])
    assert s.feed(json.dumps({"lastUpdateId": 2, "bids": [["100.7", "1"]], "asks": []})) and s.top(5) == ([[100.7, 1.0]], [])
    for junk in ("nope", "{}", '{"result":null,"id":1}', '{"bids":[["x","1"]],"asks":[]}'): assert s.feed(junk) is False, junk
    assert adapters.ADAPTERS["binance"].book_stream(dict(market_type="perp", market_symbol="X")) is None and adapters.ADAPTERS["jupiter"].book_stream({}) is None


def book_world(fakes):
    w = stream_world(fakes); settings_repo.set_many({"feed.book_idle_s": 2, "feed.stale_s": 30, "collector.enabled": False})     # books need no collector; the quote feeds stay out of the way
    from backend.repository import quotes
    return w, quotes.get_market(w["spot"])


def book_feeds(m):
    fc = FakeConnector(); f = Feeds(connector=fc); return fc, f


def test_a_book_stream_opens_when_watched_serves_depth_and_closes_when_idle(fakes):
    w, m = book_world(fakes); fc, f = book_feeds(m)
    async def go():
        assert f.book(m, 10) is None and w["spot"] in f._wanted                                               # the first look only registers the viewer
        await f._reconcile()
        await until(lambda: any(o[0].endswith("/public/spot") and o[2].sent for o in fc.opened))
        ws = next(o[2] for o in fc.opened if o[0].endswith("/public/spot") and o[2].sent)
        assert ws.sent[-1] == {"op": "subscribe", "args": ["orderbook.50.BTCUSDT"]} and f.book(m, 10) is None  # connected, no book yet
        ws.say(bybit_book("snapshot", 1, [("100", "1")] + [(str(99 - i), "1") for i in range(30)], [("101", "2")]))
        await until(lambda: f.book(m, 10))
        b = f.book(m, 10); assert b["source"] == "stream" and b["kind"] == "orderbook" and len(b["bids"]) == 10 and b["bids"][0] == [100.0, 1.0] and b["asks"] == [[101.0, 2.0]] and b["ts"] > 0
        assert f.book(m, 51) is None                                                                          # deeper than the stream: REST
        assert f.status()["exchanges"]["bybit"]["books"] == 1
        ws.say(bybit_book("delta", 2, [("100", "0")])); await until(lambda: f.book(m, 10)["bids"][0][0] == 99.0)
        await asyncio.sleep(2.2); await f._reconcile()                                                       # nobody looked for feed.book_idle_s: closed
        assert f._books == {} and ws.closed
        await stop_all(f)
    run(go())


def test_a_book_stream_needs_the_switches_and_respects_max_books(fakes):
    w, m = book_world(fakes); fc, f = book_feeds(m)
    other = dict(m, id=m["id"] + 1000, market_symbol="ETHUSDT")
    async def go():
        for sw in ({"feed.enabled": False}, {"feed.enabled": True}):
            settings_repo.set_many(sw); f._wanted[m["id"]] = (m, __import__("time").monotonic()); await f._reconcile()
            assert (f._books == {}) == (not sw["feed.enabled"])
            for b in list(f._books.values()): await b.stop()
            f._books.clear()
        exchanges_repo.update(w["ex"], stream_enabled=False); await f._reconcile(); assert f._books == {}     # the exchange's own switch
        exchanges_repo.update(w["ex"], stream_enabled=True); settings_repo.set_many({"feed.bybit.max_books": 0}); await f._reconcile(); assert f._books == {}
        assert f._plan_books() == {} and m["id"] in f._refused
        settings_repo.set_many({"feed.bybit.max_books": 1})
        f._wanted[other["id"]] = (other, __import__("time").monotonic()); f._wanted[m["id"]] = (m, __import__("time").monotonic()); want = f._plan_books()
        assert list(want) == [m["id"]]                                                                        # one slot: the lower market id
        await stop_all(f)
    run(go())


def test_a_book_stream_reconnects_and_never_serves_a_stale_or_broken_book(fakes, monkeypatch):
    w, m = book_world(fakes); fc, f = book_feeds(m)
    async def go():
        f.book(m, 5); await f._reconcile()
        await until(lambda: fc.opened and fc.opened[0][2].sent); ws = fc.opened[0][2]
        ws.say(bybit_book("snapshot", 1, [("100", "1")], [("101", "1")])); await until(lambda: f.book(m, 5))
        ws.say(bybit_book("delta", 5, [("99", "1")]))                                                         # gap: reconnect, book dropped, never served half-synced
        await until(lambda: len(fc.opened) == 2 and fc.opened[1][2].sent, 5)
        assert f._books[m["id"]].reconnects >= 1
        ws2 = fc.opened[1][2]; ws2.say(bybit_book("snapshot", 1, [("200", "1")], [("201", "1")])); await until(lambda: (f.book(m, 5) or {}).get("bids") == [[200.0, 1.0]])
        import sys; fm = sys.modules["backend.engine.feeds.common"]; real = fm.now_ms; monkeypatch.setattr(fm, "now_ms", lambda: real() + 31000); assert f.book(m, 5) is None   # silent longer than feed.stale_s
        await stop_all(f)
        for b in list(f._books.values()): await b.stop()
    run(go())


def test_binance_book_uses_the_stream_url_and_websocket_ping_frames(fakes):
    ex = H.exchange("binance"); p = H.pair("BTC", "USDT", [(ex.id, "spot", "BTCUSDT", 10.0)]); H.watch(p.id, [ex.id]); exchanges_repo.update(ex.id, stream_enabled=True)
    settings_repo.set_many({"feed.enabled": True, "feed.book_idle_s": 5}); from backend.repository import quotes
    m = quotes.get_market(p.markets[0].id); fc, f = book_feeds(m)
    async def go():
        f.book(m, 20); await f._reconcile(); await until(lambda: fc.opened)
        url, kw, ws = fc.opened[0]; assert url.endswith("/ws/btcusdt@depth20@100ms") and kw["ping_interval"] == 20 and ws.sent == []
        ws.say(json.dumps({"lastUpdateId": 1, "bids": [["10", "1"]], "asks": [["11", "1"]]})); await until(lambda: f.book(m, 20))
        assert f.book(m, 21) is None and f.book(m, 20)["asks"] == [[11.0, 1.0]]
        for b in list(f._books.values()): await b.stop()
    run(go())


def test_the_service_serves_the_stream_and_falls_back_to_rest(fakes, monkeypatch):
    w, m = book_world(fakes); calls = []
    streamed = dict(kind="orderbook", bids=[[100.0, 1.0]], asks=[[101.0, 1.0]], ts=1234, source="stream")
    monkeypatch.setattr(books_service.feeds, "book", lambda mm, d: (calls.append((mm["id"], d)), streamed if len(calls) > 1 else None)[1])
    r = books_service.market_book(w["spot"], 5)                                                                  # no stream yet: REST, but the viewer is registered
    assert r["cached"] is False and ("book", "BTCUSDT", 5) in fakes["bybit"].calls and "source" not in r
    r = books_service.market_book(w["spot"], 5)
    assert r["source"] == "stream" and r["ts"] == 1234 and r["cached"] is False and r["summary"]["spread_bps"] == pytest.approx(99.5, abs=0.5) and fakes["bybit"].calls.count(("book", "BTCUSDT", 5)) == 1
    assert [c[0] for c in calls] == [w["spot"]] * 2
    msg, wait = live._book(dict(market_id=w["spot"], depth=5)); assert msg["source"] == "stream" and wait == pytest.approx(0.25)    # read from memory at ws.push_hz
    jup = H.exchange("jupiter", "dex"); pj = H.pair("SOL", "USDC", [(jup.id, "dex", "So111", 0.0)])
    from backend.repository import quotes; quotes.save_quote(pj.markets[0].id, ts=1_000, bid=99.0, ask=101.0, price=100.0)
    monkeypatch.setattr(books_service.feeds, "book", lambda *a: pytest.fail("a DEX market never asks the streams"))
    books_service.market_book(pj.markets[0].id, 5)


def test_set_watched_replans_only_on_a_change(fakes):
    stream_world(fakes); f = _Feeds(); calls = []; f.resync = lambda: calls.append(1)
    ms = quotes_repo.watched_markets(); assert ms
    f.set_watched(ms); assert calls == [1] and f._plan()[0]                      # the list is new: re-plan, and the plan sees it
    f.set_watched(list(ms)); assert calls == [1]                                 # same ids: nothing to do
    f.set_watched(ms[:1]); assert calls == [1, 1]                                # fewer markets: re-plan
    f.set_watched([]); assert f._plan()[0] == {}                                 # nothing watched: nothing streams


def test_a_switched_on_exchange_says_why_it_is_not_streaming(fakes):
    w = stream_world(fakes); f = Feeds(); why = lambda: f._plan()[1]["bybit"]["reason"]
    assert why() == ""                                                                              # everything on: streaming, nothing to explain
    for off, text in (({"feed.enabled": False}, "feeds master switch is off"), ({"collector.enabled": False}, "collector is off")):
        settings_repo.set_many(off); assert why() == text; settings_repo.set_many({k: True for k in off})
    exchanges_repo.update(w["ex"], enabled=False); assert why() == "exchange is disabled"
    exchanges_repo.update(w["ex"], enabled=True, stream_enabled=False); assert why() == ""          # the websocket switch itself is off: plain 'off', no reason
