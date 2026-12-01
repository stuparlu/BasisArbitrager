"""Gap maths, dashboard, chart history and live books."""
import time

import pytest

from backend.repository import quotes
from backend.service import books, dashboard, history, settings as settings_service
from . import helpers as H


# ---- gap maths
def mk(**k): return dict(dict(bid=None, ask=None, price=None, fee_taker_bps=0.0), **k)


def test_route_net_math():
    g, n = dashboard.route_net(mk(ask=100.0, fee_taker_bps=10), mk(bid=101.0, fee_taker_bps=5))
    assert (round(g, 6), round(n, 6)) == (100.0, 85.0)                      # (101-100)/100 = 100 bps, minus 10 + 5
    g, n = dashboard.route_net(mk(ask=101.0, fee_taker_bps=10), mk(bid=100.0, fee_taker_bps=10))
    assert g < 0 and n < g                                                    # a loss only gets worse after fees


def test_route_net_falls_back_to_price_and_gives_none_without_one():
    assert dashboard.route_net(mk(price=100.0), mk(price=101.0))[0] == pytest.approx(100.0)
    assert dashboard.route_net(mk(ask=100.0), mk()) is None and dashboard.route_net(mk(), mk(bid=1.0)) is None
    assert dashboard.route_net(mk(ask=0, price=None), mk(bid=1.0)) is None


def priced_world(min_gap=0.0):
    w = H.world((10.0, 10.0)); H.watch(w["pair"], [w["ex_a"], w["ex_b"]], min_gap=min_gap)
    quotes.save_quote(w["m_a"], ts=1000, bid=99.9, ask=100.0, bid_depth=3.0, ask_depth=2.0)
    quotes.save_quote(w["m_b"], ts=1000, bid=101.0, ask=101.1, bid_depth=1.0, ask_depth=5.0)
    return w


def test_dashboard_ranks_routes_and_flags_alerts(client):
    w = priced_world(min_gap=50)
    s, d = client.get("/api/dashboard?user_id=1")
    assert s == 200 and d["state"]["collecting"] is False
    watch = d["watches"][0]; r = watch["routes"]
    assert watch["pair"] == "BTC/USDT" and len(watch["markets"]) == 2 and watch["best"] == r[0]
    assert (r[0]["buy"], r[0]["sell"], r[0]["gross_bps"], r[0]["net_bps"], r[0]["coins"], r[0]["alert"]) == ("bybit spot", "binance spot", 100.0, 80.0, 1.0, True)    # min(ask depth 2, bid depth 1)
    assert (r[1]["buy"], r[1]["alert"]) == ("binance spot", False) and r[1]["net_bps"] < 0


def test_dashboard_edge_cases(client):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]])
    d = client.get("/api/dashboard?user_id=1")[1]["watches"][0]
    assert d["routes"] == [] and d["best"] is None and all(m["fetched_at"] is None for m in d["markets"])        # no quotes yet
    quotes.save_quote(w["m_a"], ts=1, bid=100, ask=101)
    assert client.get("/api/dashboard?user_id=1")[1]["watches"][0]["routes"] == []                              # one priced market has no route
    assert client.get("/api/dashboard?user_id=99")[0] == 404 and client.get("/api/dashboard")[0] == 422
    assert client.get("/api/dashboard?user_id=2")[0] == 404


def test_dashboard_only_shows_the_watched_exchanges(client):
    w = priced_world(); from backend.service import watchlist
    watchlist.patch_watch(client.get("/api/watchlist")[1][0]["id"], exchange_ids=[w["ex_a"]])
    d = client.get("/api/dashboard?user_id=1")[1]["watches"][0]; assert [m["exchange"] for m in d["markets"]] == ["bybit"] and d["routes"] == []


# ---- history
def test_market_history_downsamples_and_keeps_the_last_point():
    w = H.world(); now = H.now_ms()
    H.history_many([(w["m_a"], now - (999 - i) * 1000, 100.0 + i, 101.0 + i) for i in range(1000)])
    full = history.market_history(w["m_a"], 60, 5000)
    assert full["raw_points"] == 1000 and len(full["ts"]) == 1000 and full["mid"][0] == 100.5
    small = history.market_history(w["m_a"], 60, 100)
    assert small["raw_points"] == 1000 and 90 <= len(small["ts"]) <= 101 and small["ts"][-1] == full["ts"][-1]
    assert history.market_history(w["m_a"], 60, 1)["raw_points"] == 1000 and len(history.market_history(w["m_a"], 60, 1)["ts"]) <= 51     # points floor is 20
    with pytest.raises(LookupError): history.market_history(99999)


def test_market_history_window_and_limits_follow_settings():
    w = H.world(); now = H.now_ms()
    H.history(w["m_a"], [(now - 3 * 3600_000, 100, 101), (now - 1000, 100, 101)])
    assert history.market_history(w["m_a"], 60)["raw_points"] == 1 and history.market_history(w["m_a"], 600)["raw_points"] == 2
    settings_service.update({"history.max_minutes": 30})
    assert history.market_history(w["m_a"], 600)["raw_points"] == 1             # the window is capped by the setting
    settings_service.update({"history.default_points": 20, "history.max_points": 100})
    H.history_many([(w["m_b"], now - i * 1000, 100, 101) for i in range(1, 400)])
    assert len(history.market_history(w["m_b"], 10)["ts"]) <= 21                    # no `points` given: the default setting applies
    assert 90 <= len(history.market_history(w["m_b"], 10, 5000)["ts"]) <= 101         # asking for more is capped by max_points


def test_market_history_mid_uses_price_when_present():
    w = H.world(); now = H.now_ms()
    from backend.db import tx
    with tx() as c: c.execute("INSERT INTO quote_history(pair_market_id, ts, bid, ask, price) VALUES(?,?,?,?,?)", (w["m_a"], now - 1000, 100.0, 102.0, 100.4))
    H.history(w["m_a"], [(now - 500, 100.0, 102.0)])
    assert history.market_history(w["m_a"], 5)["mid"] == [100.4, 101.0]


def test_watch_history_routes_stats_and_best_of_bucket(client):
    w = H.world((10.0, 10.0)); wl = H.watch(w["pair"], [w["ex_a"], w["ex_b"]], min_gap=50); now = H.now_ms()
    rows = []
    for i, bid_b in enumerate([100.05, 100.05, 101.0, 100.05, 100.05]):           # one spike at i=2
        ts = now - (4 - i) * 10_000
        rows += [(w["m_a"], ts, 99.9, 100.0), (w["m_b"], ts, bid_b, bid_b + 0.1)]
    H.history_many(rows)
    s, h = client.get(f"/api/history?watch_id={wl.id}&minutes=5")
    assert s == 200 and h["watch"]["id"] == wl.id and h["min_gap_bps"] == 50.0
    assert [m["label"] for m in h["markets"]] == ["bybit spot", "binance spot"] and len(h["ts"]) == 5
    route = "buy bybit spot → sell binance spot"; assert set(h["routes"]) == {route, "buy binance spot → sell bybit spot"}
    assert h["routes"][route][2] == pytest.approx(80.0, abs=0.01) and h["best"][2] == pytest.approx(80.0, abs=0.01)
    assert h["stats"]["max_net"] == pytest.approx(80.0, abs=0.01) and h["stats"]["pct_above"] == 20.0 and h["stats"]["raw_points"] == 5 and h["stats"]["points"] == 5
    assert h["prices"]["bybit spot"][0] == pytest.approx(99.95)
    small = client.get(f"/api/history?watch_id={wl.id}&minutes=5&points=20")[1]          # no downsampling needed for 5 points
    assert len(small["ts"]) == 5
    assert client.get("/api/history?watch_id=999")[0] == 404 and client.get("/api/history")[0] == 422


def test_watch_history_downsampling_keeps_the_spike():
    w = H.world((10.0, 10.0)); wl = H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); now = H.now_ms()
    rows = []
    for i in range(300):
        ts = now - (299 - i) * 1000; bid_b = 101.0 if i == 150 else 100.05
        rows += [(w["m_a"], ts, 99.9, 100.0), (w["m_b"], ts, bid_b, bid_b + 0.1)]
    H.history_many(rows)
    h = history.history(wl.id, 10, 20)
    assert h["stats"]["raw_points"] == 300 and h["stats"]["points"] < 300 and h["stats"]["max_net"] == pytest.approx(80.0, abs=0.01)   # the best moment of each bucket survives


def test_watch_history_with_no_data(client):
    w = H.world(); wl = H.watch(w["pair"], [w["ex_a"]])
    h = client.get(f"/api/history?watch_id={wl.id}")[1]
    assert h["ts"] == [] and h["routes"] == {} and h["stats"]["max_net"] is None and h["stats"]["pct_above"] is None


# ---- live books
@pytest.fixture
def book_world(fakes):
    books._cache.clear(); w = H.world(); return w


def test_book_is_cached_and_summarised(client, fakes, book_world):
    m = book_world["m_a"]; calls = lambda: [c for c in fakes["bybit"].calls if c[0] == "book"]
    s, b = client.get(f"/api/markets/{m}/book?depth=3")
    assert s == 200 and b["kind"] == "orderbook" and len(b["bids"]) == 3 and b["cached"] is False
    assert b["summary"] == dict(bid=100.0, ask=101.0, mid=100.5, spread_bps=pytest.approx(99.5, abs=0.01)) and b["market"]["pair"] == "BTC/USDT" and b["market"]["exchange"] == "bybit"
    assert client.get(f"/api/markets/{m}/book?depth=3")[1]["cached"] is True and len(calls()) == 1
    assert client.get(f"/api/markets/{m}/book?depth=4")[1]["cached"] is False and len(calls()) == 2         # another depth is another entry


def test_book_cache_ttl_and_size_follow_settings(fakes, book_world):
    m = book_world["m_a"]; settings_service.update({"book.ttl_orderbook_s": 0})
    books.market_book(m, 3); assert books.market_book(m, 3)["cached"] is False                                   # ttl 0 = never cached
    settings_service.update({"book.ttl_orderbook_s": 60, "book.cache_entries": 10})
    books.market_book(m, 3); assert books.market_book(m, 3)["cached"] is True
    for d in range(4, 16): books.market_book(m, d)
    assert len(books._cache) <= 10


def test_book_depth_is_clamped(fakes, book_world):
    m = book_world["m_a"]; settings_service.update({"book.max_depth": 7})
    assert len(books.market_book(m, 500)["bids"]) == 7 and len(books.market_book(m, 0)["bids"]) == 1 and len(books.market_book(m, -4)["bids"]) == 1


def test_dex_ladder_summary(fakes):
    books._cache.clear(); a = H.exchange("jupiter", "dex"); p = H.pair("SOL", "USDC", [(a.id, "dex", "MINT1", 0.0)])
    fakes["jupiter"].books["MINT1"] = dict(kind="quotes", levels=[dict(usd=100, sell_px=99.0, buy_px=101.0, sell_qty=1, buy_qty=1), dict(usd=500, sell_px=98.0, buy_px=102.0, sell_qty=5, buy_qty=5)])
    b = books.market_book(p.markets[0].id, 5)
    assert b["kind"] == "quotes" and b["summary"] == dict(bid=99.0, ask=101.0, mid=100.0, spread_bps=200.0)
    assert books.market_book(p.markets[0].id, 5)["cached"] is True


def test_book_errors(client, fakes, book_world, monkeypatch):
    from backend.engine import exchanges
    m = book_world["m_a"]
    assert client.get("/api/markets/99999/book")[0] == 404
    def boom(*a): raise ConnectionError("down")
    monkeypatch.setattr(fakes["bybit"], "book", boom)
    s, r = client.get(f"/api/markets/{m}/book"); assert s == 502 and "ConnectionError: down" in r["detail"]
    monkeypatch.delitem(exchanges.ADAPTERS, "bybit")
    assert client.get(f"/api/markets/{m}/book")[0] == 400
