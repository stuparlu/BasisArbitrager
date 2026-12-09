"""Quote storage, the watched-market query, and the collector."""
import time

import pytest

from backend.database import tx
from backend.engine.monitoring.orchestrator.BAMonitoringOrchestrator import BAMonitoringOrchestrator as Collector
from backend.repository import BAQuotesRepository as quotes, BASettingsRepository as settings_repo
from backend.service import BACollectorService as collector_service, BASettingsService as settings_service
from . import helpers as H

Q = dict(bid=100.0, ask=101.0, price=100.5, bid_depth=1.0, ask_depth=2.0)


def count(table): 
    with tx() as c: return c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---- quotes repository
def test_save_quote_writes_latest_and_history():
    w = H.world(); quotes.save_quote(w["m_a"], ts=1000, **Q)
    with tx() as c:
        l = c.execute("SELECT bid, ask, price, bid_depth, ask_depth FROM latest_quotes WHERE pair_market_id=?", (w["m_a"],)).fetchone()
        h = c.execute("SELECT ts, bid FROM quote_history WHERE pair_market_id=?", (w["m_a"],)).fetchall()
    assert tuple(l) == (100.0, 101.0, 100.5, 1.0, 2.0) and [tuple(r) for r in h] == [(1000, 100.0)]


def test_save_quote_overwrites_latest_and_upserts_the_same_cycle():
    w = H.world()
    quotes.save_quote(w["m_a"], ts=1000, **Q)
    quotes.save_quote(w["m_a"], ts=1000, **dict(Q, bid=99.0))           # same cycle ts: the history row is replaced
    quotes.save_quote(w["m_a"], ts=2000, **dict(Q, bid=98.0))           # next cycle: a new row
    assert count("latest_quotes") == 1 and count("quote_history") == 2
    with tx() as c: assert [r[0] for r in c.execute("SELECT bid FROM quote_history ORDER BY ts")] == [99.0, 98.0] and c.execute("SELECT bid FROM latest_quotes").fetchone()[0] == 98.0


def test_save_quote_for_a_deleted_market_is_ignored():
    quotes.save_quote(99999, ts=1, **Q)                                   # the market vanished while its quote was being fetched
    assert count("latest_quotes") == 0 and count("quote_history") == 0


def test_save_quote_default_timestamp_is_now():
    w = H.world(); quotes.save_quote(w["m_a"], **Q)
    with tx() as c: assert abs(c.execute("SELECT ts FROM quote_history").fetchone()[0] - H.now_ms()) < 5000


def test_prune_history_only_removes_old_rows():
    w = H.world(); now = H.now_ms()
    H.history(w["m_a"], [(now - 8 * 86400_000, 1, 2), (now - 2 * 86400_000, 1, 2), (now, 1, 2)])
    assert quotes.prune_history(7) == 1 and count("quote_history") == 2
    assert quotes.prune_history(0.5) == 1 and count("quote_history") == 1


def test_history_readers():
    w = H.world(); now = H.now_ms()
    H.history(w["m_a"], [(now - 120_000, 100, 101), (now - 30_000, 100, 101)]); H.history(w["m_b"], [(now - 30_000, 99, 100)])
    assert len(quotes.market_history_rows(w["m_a"], 1)) == 1 and len(quotes.market_history_rows(w["m_a"], 5)) == 2
    with pytest.raises(LookupError): quotes.market_history_rows(99999, 5)
    assert len(quotes.history_rows([w["m_a"], w["m_b"]], 5)) == 3 and quotes.history_rows([], 5) == []
    assert len(quotes.history_rows_between([w["m_a"]], now - 60_000, now)) == 1 and quotes.history_rows_between([], 0, now) == []
    assert [r["ts"] for r in quotes.history_rows([w["m_a"]], 5)] == sorted(r["ts"] for r in quotes.history_rows([w["m_a"]], 5))


def test_markets_with_quotes_skips_disabled_markets_and_exchanges():
    w = H.world(); quotes.save_quote(w["m_a"], ts=1, **Q)
    rows = {m["id"]: m for m in quotes.markets_with_quotes(w["pair"])}
    assert rows[w["m_a"]]["bid"] == 100.0 and rows[w["m_b"]]["bid"] is None and rows[w["m_a"]]["exchange"] == "bybit"      # no quote yet = None
    with tx() as c: c.execute("UPDATE pair_markets SET enabled=0 WHERE id=?", (w["m_b"],))
    assert [m["id"] for m in quotes.markets_with_quotes(w["pair"])] == [w["m_a"]]
    with tx() as c: c.execute("UPDATE exchanges SET enabled=0 WHERE id=?", (w["ex_a"],))
    assert quotes.markets_with_quotes(w["pair"]) == []
    assert {m["id"] for m in quotes.pair_markets(w["pair"])} == {w["m_a"], w["m_b"]}                                   # pair_markets ignores enabled flags


def test_get_market():
    w = H.world(); m = quotes.get_market(w["m_a"])
    assert (m["exchange"], m["base_symbol"], m["quote_symbol"], m["market_symbol"], m["api_base"]) == ("bybit", "BTC", "USDT", "BTCUSDT", "https://api.bybit.test")
    assert quotes.get_market(99999) is None


# ---- watched_markets
@pytest.mark.skip(reason="STALE: the watchlist table became opportunities (migration 0011)")
def test_watched_markets_rules():
    w = H.world(); assert quotes.watched_markets() == []                    # nothing on a watchlist yet
    wl = H.watch(w["pair"], [w["ex_a"]])
    assert [m["id"] for m in quotes.watched_markets()] == [w["m_a"]]        # only the exchanges named on the watch
    from backend.service import BAWatchlistService as wls
    wls.patch_watch(wl.id, exchange_ids=[w["ex_a"], w["ex_b"]]); assert {m["id"] for m in quotes.watched_markets()} == {w["m_a"], w["m_b"]}
    with tx() as c: c.execute("UPDATE pair_markets SET enabled=0 WHERE id=?", (w["m_b"],))
    assert [m["id"] for m in quotes.watched_markets()] == [w["m_a"]]
    with tx() as c: c.execute("UPDATE exchanges SET enabled=0 WHERE id=?", (w["ex_a"],))
    assert quotes.watched_markets() == []
    with tx() as c: c.execute("UPDATE exchanges SET enabled=1 WHERE id=?", (w["ex_a"],)); c.execute("UPDATE watchlist SET enabled=0")
    assert quotes.watched_markets() == []                                   # a disabled watch row is not collected


def test_a_market_watched_by_two_users_is_listed_once():
    from backend.service import BAUsersService as users
    w = H.world(); bob = users.add_user("bob"); H.watch(w["pair"], [w["ex_a"]]); H.watch(w["pair"], [w["ex_a"]], user_id=bob.id)
    assert [m["id"] for m in quotes.watched_markets()] == [w["m_a"]]


# ---- collector
def watched_world(fakes, fees=(10.0, 10.0)):
    w = H.world(fees); H.watch(w["pair"], [w["ex_a"], w["ex_b"]])
    fakes["bybit"].quotes["BTCUSDT"] = dict(Q); fakes["binance"].quotes["BTCUSDT"] = dict(bid=102.0, ask=103.0, price=102.5)
    return w


def test_run_cycle_stores_quotes_for_every_watched_market(fakes):
    w = watched_world(fakes); c = Collector(); c.run_cycle()
    s = c.snapshot(); assert (s["runs"], s["markets"], s["errors"]) == (1, 2, {}) and s["took_s"] is not None and s["last_run_ms"] is not None
    assert count("latest_quotes") == 2 and count("quote_history") == 2
    with tx() as cur: assert len({r[0] for r in cur.execute("SELECT ts FROM quote_history")}) == 1             # one timestamp per cycle
    c.run_cycle(); assert c.snapshot()["runs"] == 2 and count("latest_quotes") == 2


def test_run_cycle_collects_errors_without_aborting(fakes):
    w = watched_world(fakes); fakes["bybit"].quotes["BTCUSDT"] = ConnectionError("timeout")
    c = Collector(); c.run_cycle()
    assert c.snapshot()["errors"] == {w["m_a"]: "ConnectionError: timeout"} and count("latest_quotes") == 1       # the other market was still saved
    fakes["bybit"].quotes["BTCUSDT"] = dict(Q); c.run_cycle(); assert c.snapshot()["errors"] == {}                # errors clear on a good cycle


def test_run_cycle_without_an_adapter(fakes, monkeypatch):
    from backend.engine import exchange
    w = watched_world(fakes); monkeypatch.delitem(exchange.ADAPTERS, "binance")
    c = Collector(); c.run_cycle()
    assert "no fetcher/validator for exchange 'binance'" in c.snapshot()["errors"][w["m_b"]] and count("latest_quotes") == 1


@pytest.mark.parametrize("workers", [1, 4])
def test_workers_give_the_same_result(fakes, workers):
    w = watched_world(fakes); settings_service.update({"collector.workers": workers})
    c = Collector(); c.run_cycle()
    assert c.snapshot()["errors"] == {} and count("quote_history") == 2
    assert sorted(x for x in (fakes["bybit"].calls + fakes["binance"].calls)) == [("fetch", "BTCUSDT"), ("fetch", "BTCUSDT")]


def test_cycle_prunes_old_history_when_due(fakes):
    w = watched_world(fakes); H.history(w["m_a"], [(H.now_ms() - 10 * 86400_000, 1, 2)])
    c = Collector(); c.run_cycle()
    assert count("quote_history") == 2                                       # the 10-day-old row went, the two new ones stayed
    H.history(w["m_a"], [(H.now_ms() - 10 * 86400_000, 1, 2)]); c.run_cycle()
    assert count("quote_history") == 5                                       # 2 + the old row again + 2 new ones: not pruned again within prune_every_s


def test_snapshot_reads_settings_and_switch_is_persistent():
    c = Collector(); s = c.snapshot(with_errors=False)
    assert (s["collecting"], s["interval_s"], s["history_days"]) == (False, 10, 7) and "errors" not in s
    c.configure(True); assert c.snapshot()["collecting"] is True and settings_repo.value("collector.enabled") is True
    settings_repo.invalidate(); assert Collector().snapshot()["collecting"] is True                      # a new process would see it too
    settings_service.update({"collector.interval_s": 33, "collector.history_days": 3}); s = c.snapshot()
    assert (s["interval_s"], s["history_days"]) == (33, 3)
    c.configure(False); assert settings_repo.value("collector.enabled") is False
    c.configure(None); assert settings_repo.value("collector.enabled") is False                          # None leaves it alone


def test_collector_thread_collects_only_while_enabled(fakes):
    watched_world(fakes); c = Collector()
    c.start(); time.sleep(1.7); assert c.snapshot()["runs"] == 0          # off: idle
    c.configure(True)
    for _ in range(60):
        if c.snapshot()["runs"]: break
        time.sleep(0.1)
    c.stop(); assert c.snapshot()["runs"] >= 1 and count("latest_quotes") == 2


def test_collector_resumes_after_restart_when_enabled(fakes):
    watched_world(fakes); settings_service.update({"collector.enabled": True})
    c = Collector(); c.start()                                            # a fresh process: nobody calls configure()
    for _ in range(60):
        if c.snapshot()["runs"]: break
        time.sleep(0.1)
    c.stop(); assert c.snapshot()["runs"] >= 1


def test_collector_stays_idle_when_the_database_is_unreachable(monkeypatch):
    monkeypatch.setattr(settings_repo, "value", lambda key: (_ for _ in ()).throw(RuntimeError("db down")))
    assert Collector._enabled() is False


def test_collector_http_api(client, fakes):
    w = watched_world(fakes)
    s, state = client.get("/api/state"); assert s == 200 and state["collecting"] is False and state["runs"] == 0
    assert client.post("/api/collector", {"collecting": True})[1]["collecting"] is True and client.get("/api/state")[1]["collecting"] is True
    assert client.post("/api/collector", {"collecting": False})[1]["collecting"] is False
    assert client.post("/api/collector", {})[0] == 422 and client.post("/api/settings", {"collecting": True})[0] == 405          # the old endpoint is gone
    s, state = client.post("/api/refresh"); assert s == 200 and state["runs"] >= 1 and count("quote_history") == 2
