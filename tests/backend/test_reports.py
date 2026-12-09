"""Arbitrage reports: the analysis (hits, streaks, windows), validation, storage and API."""
import pytest

from backend.database import tx
from backend.service import BAReportsService as reports, BASettingsService as settings_service
from . import helpers as H

HITS = set(range(5, 10)) | {15, 16, 20, 28, 29, 35, 36}
MISSING = set(range(30, 35))                       # the collector was off here


def plant(w, now, hits=HITS, missing=MISSING, spike_at=20, n=60, step=10_000):
    """Market A always asks 100.0; market B bids 100.5 on `hits` (net 30 bps after two 10 bps fees), 101.0 at `spike_at` (net 80), else 100.05 (net -15)."""
    rows = []
    for i in range(n):
        if i in missing: continue
        ts = now - (n - 1 - i) * step
        bid = 101.0 if i == spike_at else 100.5 if i in hits else 100.05
        rows += [(w["m_a"], ts, 99.9, 100.0), (w["m_b"], ts, bid, bid + 0.1)]
    H.history_many(rows)


@pytest.fixture
def rw():
    w = H.world((10.0, 10.0)); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); w["now"] = H.now_ms(); plant(w, w["now"]); return w


def test_report_numbers(rw):
    r = reports.create(1, "r1", minutes=30)
    assert (r["name"], r["pairs_checked"], r["samples"], r["min_net_bps"]) == ("r1", 1, 55, 0) and r["period_to"] - r["period_from"] == 30 * 60_000
    [p] = r["pairs"]
    assert (p["pair"], p["samples"], p["hits"], p["max_net_bps"], p["avg_net_bps"]) == ("BTC/USDT", 55, 12, 80.0, 34.17)
    assert (p["available_s"], p["longest_s"], p["windows"]) == (120.0, 50.0, 5)                  # 12 cycles of 10 s; the longest streak is 5 cycles
    assert p["best_route"] == "buy bybit spot → sell binance spot" and p["pair_id"] == rw["pair"]
    assert p["first_seen"] < p["last_seen"] and p["last_seen"] - p["first_seen"] == (36 - 5) * 10_000
    assert [(x["buy_label"], x["sell_label"], x["hits"], x["max_net_bps"], x["buy_fee_bps"], x["sell_fee_bps"]) for x in p["routes"]] == [("bybit spot", "binance spot", 12, 80.0, 10.0, 10.0)]
    assert [w["duration_s"] for w in p["window_list"]] == [50.0, 20.0, 10.0, 20.0, 20.0]         # a streak breaks at a drop AND at a collector gap
    assert [w["max_net_bps"] for w in p["window_list"]] == [30.0, 30.0, 80.0, 30.0, 30.0]
    assert [w["start_ts"] for w in p["window_list"]] == sorted(w["start_ts"] for w in p["window_list"])


def test_threshold_decides_what_counts(rw):
    r = reports.create(1, "hi", minutes=30, min_net_bps=50); [p] = r["pairs"]
    assert (p["hits"], p["windows"], p["available_s"], p["longest_s"], p["max_net_bps"]) == (1, 1, 10.0, 10.0, 80.0)
    r = reports.create(1, "none", minutes=30, min_net_bps=85)
    assert r["pairs"] == [] and r["pairs_checked"] == 1 and r["samples"] == 55                    # still saved: "nothing found" is a result
    r = reports.create(1, "low", minutes=30, min_net_bps=-20); [p] = r["pairs"]
    assert p["hits"] == 55                                                                         # every sample is above -20 bps (net is -15 at worst)


def test_report_covers_only_the_asked_period(rw):
    r = reports.create(1, "recent", minutes=2)                              # only the last ~12 samples (indexes 48..59): no hits there
    assert r["samples"] <= 13 and r["pairs"] == []
    r = reports.create(1, "explicit", from_ts=rw["now"] - 30 * 60_000, to_ts=rw["now"]); assert r["samples"] == 55 and len(r["pairs"]) == 1


def test_many_windows_are_capped_by_the_setting():
    w = H.world((10.0, 10.0)); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); now = H.now_ms()
    plant(w, now, hits={i for i in range(60) if i % 2 == 0}, missing=set(), spike_at=-1)         # 30 one-cycle windows
    settings_service.update({"reports.max_windows": 10})
    [p] = reports.create(1, "capped", minutes=30)["pairs"]
    assert p["windows"] == 30 and len(p["window_list"]) == 10 and p["hits"] == 30 and p["available_s"] == 300.0


def test_two_directions_and_two_pairs(rw):
    ex = H.exchange("kraken")
    p2 = H.pair("ETH", "USDT", [(rw["ex_a"], "spot", "ETHUSDT", 0.0), (ex.id, "spot", "ETHUSDT", 0.0)]); H.watch(p2.id, [rw["ex_a"], ex.id])
    ma, mk = p2.markets[0].id, p2.markets[1].id; now = rw["now"]
    H.history(ma, [(now - 20_000, 100.0, 101.0), (now - 10_000, 100.0, 101.0)]); H.history(mk, [(now - 20_000, 103.0, 104.0), (now - 10_000, 99.0, 99.5)])   # sell on kraken first, then buy there
    r = reports.create(1, "two", minutes=30)
    by = {p["pair"]: p for p in r["pairs"]}; assert set(by) == {"BTC/USDT", "ETH/USDT"} and r["pairs_checked"] == 2
    routes = {(x["buy_label"], x["sell_label"]): x for x in by["ETH/USDT"]["routes"]}
    assert set(routes) == {("bybit spot", "kraken spot"), ("kraken spot", "bybit spot")} and by["ETH/USDT"]["hits"] == 2                  # both directions were above 0 once
    assert routes[("bybit spot", "kraken spot")]["max_net_bps"] == pytest.approx((103 - 101) / 101 * 1e4, abs=0.01)


def test_report_uses_the_fees_of_the_moment(rw):
    from backend.service import BAPairsService as pairs
    pairs.patch_market(rw["m_a"], fee_taker_bps=0.0); pairs.patch_market(rw["m_b"], fee_taker_bps=0.0)
    [p] = reports.create(1, "nofees", minutes=30)["pairs"]
    assert p["max_net_bps"] == 100.0 and p["routes"][0]["buy_fee_bps"] == 0.0                     # the fees at report time are frozen in


def test_report_name_default_and_validation(rw):
    assert reports.create(1, minutes=30)["name"].startswith("Report 20")
    assert reports.create(1, "  spaced  ", minutes=30)["name"] == "spaced"
    for kwargs, msg in [(dict(name="x" * 65), "too long"), (dict(minutes=0), "between 1 minute and 7 days"), (dict(minutes=7 * 1440 + 1), "between 1 minute and 7 days"),
                        (dict(from_ts=5), "both from_ts and to_ts"), (dict(from_ts=5, to_ts=5), "must end after"), (dict(min_net_bps=1e9), "min_net_bps"), (dict(min_net_bps=-5000), "min_net_bps")]:
        with pytest.raises(ValueError, match=msg): reports.create(1, **{"minutes": 30, **kwargs})
    with pytest.raises(LookupError, match="user 99"): reports.create(99, minutes=30)


def test_period_limit_follows_history_retention(rw):
    settings_service.update({"collector.history_days": 30}); assert reports.create(1, minutes=14 * 1440)["samples"] == 55
    settings_service.update({"collector.history_days": 1})
    with pytest.raises(ValueError, match="between 1 minute and 1 days"): reports.create(1, minutes=2 * 1440)


def test_no_data_in_the_period_is_an_error(rw):
    with pytest.raises(ValueError, match="no stored quotes in that period"): reports.create(1, from_ts=1000, to_ts=2000)
    from backend.repository import BADatabaseRepository as database
    database.reset()
    with pytest.raises(ValueError, match="no stored quotes"): reports.create(1, minutes=30)           # nothing on the watchlist at all


def test_report_ignores_markets_not_on_the_watch_and_other_users(rw):
    from backend.service import BAUsersService as users
    bob = users.add_user("bob")
    with pytest.raises(ValueError, match="no stored quotes"): reports.create(bob.id, minutes=30)      # bob watches nothing
    from backend.service import BAWatchlistService as watchlist
    wl = [w for w in watchlist.list_watchlist(1)][0]; watchlist.patch_watch(wl.id, exchange_ids=[rw["ex_a"]])
    assert reports.create(1, minutes=30)["pairs"] == []                                               # one exchange: no route can exist


# ---- storage and API
def test_report_api(client, rw):
    assert client.get("/api/reports")[1] == []
    s, r = client.post("/api/reports", {"user_id": 1, "name": "api", "minutes": 30}); assert s == 200 and r["id"] and len(r["pairs"]) == 1
    s, rows = client.get("/api/reports?user_id=1"); assert [(x["id"], x["name"], x["pairs_found"], x["pairs_checked"]) for x in rows] == [(r["id"], "api", 1, 1)]
    assert client.get("/api/reports?user_id=2")[1] == []
    assert client.get(f"/api/reports/{r['id']}")[1]["pairs"][0]["routes"][0]["hits"] == 12
    assert client.get("/api/reports/999")[0] == 404
    r2 = client.post("/api/reports", {"user_id": 1, "minutes": 30})[1]
    assert [x["id"] for x in client.get("/api/reports")[1]] == [r2["id"], r["id"]]                    # newest first
    for body, status in [({"user_id": 99, "minutes": 30}, 404), ({"user_id": 1, "minutes": 0}, 400), ({"user_id": 1, "minutes": 30, "min_net_bps": 1e9}, 400),
                         ({"minutes": 30}, 422), ({"user_id": 1, "from_ts": 1000, "to_ts": 2000}, 400)]:
        assert client.post("/api/reports", body)[0] == status, body
    assert client.delete(f"/api/reports/{r['id']}") == (200, {"deleted": r["id"]}) and client.delete(f"/api/reports/{r['id']}")[0] == 404
    with tx() as c: assert c.execute("SELECT COUNT(*) FROM report_pairs").fetchone()[0] == 1          # only r2's pair is left
    client.delete(f"/api/reports/{r2['id']}")
    with tx() as c: assert [c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("reports", "report_pairs", "report_routes", "report_windows")] == [0, 0, 0, 0]


def test_report_survives_deleting_its_pair(client, rw):
    r = client.post("/api/reports", {"user_id": 1, "minutes": 30})[1]
    client.delete(f"/api/pairs/{rw['pair']}")
    p = client.get(f"/api/reports/{r['id']}")[1]["pairs"][0]
    assert p["pair"] == "BTC/USDT" and p["pair_id"] is None and p["hits"] == 12 and len(p["routes"]) == 1


def test_report_is_a_snapshot(client, rw):
    r = client.post("/api/reports", {"user_id": 1, "minutes": 30})[1]; before = client.get(f"/api/reports/{r['id']}")[1]
    with tx() as c: c.execute("DELETE FROM quote_history"); c.execute("UPDATE pair_markets SET fee_taker_bps=0")
    assert client.get(f"/api/reports/{r['id']}")[1] == before                                         # prices and fees changed, the report did not
