"""Gap maths, dashboard, chart history and live books."""
import time

import pytest

from backend.repository import BAQuotesRepository as quotes
from backend.service import BABooksService as books, BADashboardService as dashboard, BAHistoryService as history, BASettingsService as settings_service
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


def test_route_net_keeps_tiny_btc_prices():
    g, n = dashboard.route_net(mk(ask=1e-8, fee_taker_bps=10), mk(bid=1.01e-8, fee_taker_bps=5))
    assert (round(g, 6), round(n, 6)) == (100.0, 85.0)                      # a 1e-8 BTC price is a real price, not a missing one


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
    w = priced_world()
    from backend.service import BAWatchlistService as watchlist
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
    from backend.database import tx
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


# ---- live books: the collector cycle fetches them, the request only registers the demand (docs/memory-plan.md 3.2)
def book_calls(fakes): return [c for c in fakes["bybit"].calls if c[0] == "book"]


@pytest.fixture
def book_world(fakes):
    from backend.engine import memory
    memory.clear(); return H.world()


def test_a_book_request_only_registers_the_demand_until_a_cycle_fetches_it(client, fakes, book_world):
    from backend.engine import memory
    from backend.engine.monitoring.orchestrator import scheduler
    m = book_world["m_a"]
    s, b = client.get(f"/api/markets/{m}/book?depth=3")
    assert s == 200 and b["kind"] == "orderbook" and b["bids"] == [] and b["pending"] is True and b["cached"] is False     # nothing is fetched by the request
    assert memory.wanted_books(H.now_ms()) == {m: 3} and book_calls(fakes) == []
    scheduler.run(time.time())
    s, b = client.get(f"/api/markets/{m}/book?depth=3")
    assert b["pending"] is False and len(b["bids"]) == 3 and b["cached"] is False and b["age_s"] is not None
    assert b["summary"] == dict(bid=100.0, ask=101.0, mid=100.5, spread_bps=pytest.approx(99.5, abs=0.01)) and b["market"]["pair"] == "BTC/USDT" and b["market"]["exchange"] == "bybit"
    assert len(book_calls(fakes)) == 1


def test_two_viewers_of_one_market_cost_one_fetch_at_the_deepest_depth(client, fakes, book_world):
    from backend.engine import memory
    from backend.engine.monitoring.orchestrator import scheduler
    m = book_world["m_a"]
    client.get(f"/api/markets/{m}/book?depth=3"); client.get(f"/api/markets/{m}/book?depth=7")
    assert memory.wanted_books(H.now_ms()) == {m: 7}                                                                   # the deepest depth wins
    scheduler.run(time.time())
    calls = book_calls(fakes); assert len(calls) == 1 and calls[0][2] == 7
    assert len(client.get(f"/api/markets/{m}/book?depth=3")[1]["bids"]) == 3 and len(client.get(f"/api/markets/{m}/book?depth=7")[1]["bids"]) == 7


def test_a_book_younger_than_one_cycle_is_not_fetched_again(fakes, book_world):
    from backend.engine.monitoring.orchestrator import scheduler
    m = book_world["m_a"]
    from backend.engine import memory
    books.market_book(m, 3); scheduler.run(time.time()); assert len(book_calls(fakes)) == 1
    books.market_book(m, 3); scheduler.run(time.time()); assert len(book_calls(fakes)) == 1                    # younger than one cycle: no second call
    memory.put_book(m, dict(memory.book(m), ts=int(time.time() * 1000) - 600_000))                             # an old book is fetched again
    books.market_book(m, 3); scheduler.run(time.time()); assert len(book_calls(fakes)) == 2


def test_book_depth_is_clamped_and_the_demand_carries_the_clamp(fakes, book_world):
    from backend.engine import memory
    from backend.engine.monitoring.orchestrator import scheduler
    m = book_world["m_a"]; settings_service.update({"book.max_depth": 7})
    assert books.market_book(m, 500)["pending"] is True and books.market_book(m, 0)["pending"] is True and memory.wanted_books(H.now_ms()) == {m: 7}
    scheduler.run(time.time()); assert len(books.market_book(m, 500)["bids"]) == 7 and len(books.market_book(m, 0)["bids"]) == 1


def test_dex_live_view_is_the_latest_stored_quote_and_never_calls_the_venue(fakes):
    from backend.engine import memory
    memory.clear(); a = H.exchange("jupiter", "dex"); p = H.pair("SOL", "USDC", [(a.id, "dex", "MINT1", 0.0)]); mid = p.markets[0].id
    with pytest.raises(ValueError, match="no quote is stored for this market yet"): books.market_book(mid, 5)
    quotes.save_quote(mid, ts=1_000, bid=99.0, ask=101.0, price=100.0)
    b = books.market_book(mid, 5)
    assert b["kind"] == "quote" and b["summary"] == dict(bid=99.0, ask=101.0, mid=100.0, spread_bps=200.0) and b["fetched_at"] == b["ts"] and b["fetched_at"] > 1_000_000_000_000
    assert b["cached"] is False and b["age_s"] is not None and b["market"]["market_type"] == "dex" and b["market"]["market_symbol"] is None
    assert fakes["jupiter"].calls == []                                                                          # nothing was asked of the venue


def test_a_book_error_lands_in_the_collector_state_and_the_view_stays_pending(client, fakes, book_world):
    from backend.engine import collector
    m = book_world["m_a"]
    def boom(*a): raise ConnectionError("down")
    fakes["bybit"].book = boom
    assert client.get(f"/api/markets/{m}/book")[1]["pending"] is True
    collector.run_cycle(); assert "ConnectionError: down" in collector.snapshot()["errors"][m]                                                       # the error is in state.errors, not in the book
    assert client.get(f"/api/markets/{m}/book")[1]["pending"] is True
    assert client.get("/api/markets/99999/book")[0] == 404


# ---- explicit window (from_ts..to_ts), bounds, snapshot counter
def _planted(n=600, step=60_000):
    """n rows, one per `step` ms, the newest at now; a spike of +80 bps net at row n//2."""
    w = H.world((10.0, 10.0)); wl = H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); now = H.now_ms(); rows = []
    for i in range(n):
        ts = now - (n - 1 - i) * step; bid_b = 101.0 if i == n // 2 else 100.05
        rows += [(w["m_a"], ts, 99.9, 100.0), (w["m_b"], ts, bid_b, bid_b + 0.1)]
    H.history_many(rows); return wl, now


def test_history_window_counts_rows_inside_and_reports_bounds(client):
    wl, now = _planted(600)
    full = client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 700 * 60_000}&to_ts={now + 99999}")[1]
    assert full["stats"]["raw_points"] == 600 and full["bounds"] == dict(first_ts=now - 599 * 60_000, last_ts=now)
    assert full["window"]["to_ts"] <= H.now_ms() + 5 and full["window"]["from_ts"] == now - 700 * 60_000       # a future to_ts is clamped to now
    part = client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 59 * 60_000}&to_ts={now}")[1]
    assert part["stats"]["raw_points"] == 60 and len(part["ts"]) == 60 and part["ts"][0] >= now - 59 * 60_000
    narrower = client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 9 * 60_000}&to_ts={now}")[1]
    assert narrower["stats"]["raw_points"] < part["stats"]["raw_points"] < full["stats"]["raw_points"]            # zoom out counts more snapshots, zoom in fewer


def test_history_zoom_gets_finer_data_than_the_same_points_cap_over_a_wide_window(client):
    wl, now = _planted(600)
    wide = client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 700 * 60_000}&to_ts={now}&points=100")[1]
    assert wide["stats"]["raw_points"] == 600 and len(wide["ts"]) <= 101 and wide["stats"]["max_net"] == pytest.approx(80.0, abs=0.01)   # spike survives zoom-out
    zoomed = client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 80 * 60_000}&to_ts={now}&points=100")[1]
    assert len(zoomed["ts"]) == 81 and zoomed["stats"]["raw_points"] == 81                                       # zoomed in: every raw snapshot


def test_history_window_is_not_capped_by_max_minutes_but_the_minutes_shortcut_is(client):
    wl, now = _planted(600)
    settings_service.update({"history.max_minutes": 30})
    assert client.get(f"/api/history?watch_id={wl.id}&minutes=600")[1]["stats"]["raw_points"] <= 31
    assert client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 700 * 60_000}&to_ts={now}")[1]["stats"]["raw_points"] == 600


def test_history_window_validation(client):
    wl, now = _planted(5)
    for q in (f"from_ts={now}&to_ts={now}", f"from_ts={now}&to_ts={now - 1000}", f"from_ts={now}", f"to_ts={now}"):
        assert client.get(f"/api/history?watch_id={wl.id}&{q}")[0] == 400, q
    assert client.get(f"/api/history?watch_id={wl.id}&from_ts=abc&to_ts=1")[0] == 422
    assert client.get(f"/api/history?watch_id={wl.id}&from_ts={now - 5 * 60_000}&to_ts={now}")[0] == 200


def test_history_bounds_without_data_and_with_minutes_only(client):
    w = H.world(); wl = H.watch(w["pair"], [w["ex_a"]])
    h = client.get(f"/api/history?watch_id={wl.id}")[1]
    assert h["bounds"] == dict(first_ts=None, last_ts=None) and h["window"]["to_ts"] - h["window"]["from_ts"] == 60 * 60_000


# ---- DEX rows: route / impact, gas in the net gap, per-exchange quote age
def dex_world():
    from backend.repository import BAQuotesRepository as quotes
    by, jp = H.exchange("bybit"), H.exchange("jupiter", "dex")
    p = H.pair("SOL", "USDC", [(by.id, "spot", "SOLUSDC", 10.0), (jp.id, "dex", "MINT1", 0.0)]); H.watch(p.id, [by.id, jp.id])
    mb, mj = p.markets[0].id, p.markets[1].id
    quotes.save_quote(mb, ts=1000, bid=99.9, ask=100.0, bid_depth=5.0, ask_depth=5.0)
    quotes.save_quote(mj, ts=1000, bid=102.0, ask=102.5, price=102.25, route="jupiterz rfq / metis onchain", impact_bps=20.0)
    return dict(pair=p.id, mb=mb, mj=mj)


def route(client, buy, sell):
    r = client.get("/api/dashboard?user_id=1")[1]["watches"][0]["routes"]
    return next(x for x in r if (x["buy"], x["sell"]) == (buy, sell))


def test_dex_markets_carry_their_route_impact_gas_and_quote_age_limit(client):
    from backend.service import BASettingsService as settings_service
    dex_world(); settings_service.update({"dex.jupiter.gas_usd": 1.0})
    ms = {m["label"]: m for m in client.get("/api/dashboard?user_id=1")[1]["watches"][0]["markets"]}
    j, b = ms["jupiter dex"], ms["bybit spot"]
    assert (j["route"], j["impact_bps"], j["gas_bps"], j["max_age_s"]) == ("jupiterz rfq / metis onchain", 20.0, 20.0, 30)           # $1 on a $500 quote = 20 bps; no own age limit: the global 30 s
    assert (b["route"], b["impact_bps"], b["gas_bps"]) == (None, None, 0.0)


def test_gas_is_folded_into_the_net_gap_of_a_route_with_a_dex_leg(client):
    from backend.service import BASettingsService as settings_service
    dex_world()
    r = route(client, "bybit spot", "jupiter dex"); assert (r["gross_bps"], r["net_bps"]) == (200.0, 190.0)                           # (102-100)/100, minus the bybit fee of 10
    settings_service.update({"dex.jupiter.gas_usd": 1.0, "dex.jupiter.quote_usd": 500.0})
    assert route(client, "bybit spot", "jupiter dex")["net_bps"] == 170.0                                                              # minus 1/500 = 20 bps of gas
    assert route(client, "jupiter dex", "bybit spot")["net_bps"] == pytest.approx(route(client, "jupiter dex", "bybit spot")["gross_bps"] - 10.0 - 20.0, abs=0.01)   # the gas applies on whichever side the DEX is


def test_a_dex_can_have_its_own_quote_age_limit(client):
    from backend.database import tx
    from backend.service import BASettingsService as settings_service
    w = dex_world()
    with tx() as c: c.execute("UPDATE latest_quotes SET fetched_at = ? WHERE pair_market_id = ?", (H.now_ms() - 10_000, w["mj"]))          # the DEX quote is 10 s old
    ms = {m["label"]: m for m in client.get("/api/dashboard?user_id=1")[1]["watches"][0]["markets"]}
    assert ms["jupiter dex"]["stale"] is False and ms["jupiter dex"]["max_age_s"] == 30
    settings_service.update({"dex.jupiter.max_quote_age_s": 5})
    d = client.get("/api/dashboard?user_id=1")[1]["watches"][0]; ms = {m["label"]: m for m in d["markets"]}
    assert (ms["jupiter dex"]["stale"], ms["jupiter dex"]["max_age_s"]) == (True, 5) and (ms["bybit spot"]["stale"], ms["bybit spot"]["max_age_s"]) == (False, 30) and d["routes"] == []   # only that DEX is held to 5 s


def test_history_and_reports_use_the_same_all_in_cost(client):
    from backend.service import BAReportsService as reports, BASettingsService as settings_service, BAWatchlistService as watchlist
    w = dex_world(); now = H.now_ms(); wl = client.get("/api/watchlist")[1][0]["id"]; watchlist.patch_watch(wl, min_gap_bps=180)
    H.history_many([(w["mb"], now - 60_000 + i * 1000, 99.9, 100.0) for i in range(5)] + [(w["mj"], now - 60_000 + i * 1000, 102.0, 102.5) for i in range(5)])
    key = "buy bybit spot → sell jupiter dex"
    assert client.get(f"/api/history?watch_id={wl}")[1]["routes"][key][0] == 190.0 and len(reports.create(1, "no gas", minutes=30)["pairs"]) == 1
    settings_service.update({"dex.jupiter.gas_usd": 1.0})
    assert client.get(f"/api/history?watch_id={wl}")[1]["routes"][key][0] == 170.0 and len(reports.create(1, "gas", minutes=30)["pairs"]) == 0
