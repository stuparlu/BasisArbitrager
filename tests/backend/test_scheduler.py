"""The collector scheduler: the staleness queue with a request budget per exchange, parallel runners that store their results in
one transaction, batch exchanges, the memory store, the database connection gate and the quote-age limit of the dashboard."""
import threading, time

import pytest

from backend import database as db
from backend.database import tx
from backend.database.BADatabaseGate import BADatabaseGate as Gate
from backend.engine.monitoring.orchestrator.BAMonitoringOrchestrator import BAMonitoringOrchestrator as Collector
from backend.engine import exchange
from backend.engine import memory
from backend.engine.monitoring.orchestrator import scheduler
from backend.engine.monitoring.orchestrator.BAMonitoringRestRateLimiter import BAMonitoringRestRateLimiter as Limiter
from backend.repository import BAQuotesRepository as quotes
from backend.service import BADashboardService as dashboard, BASettingsService as settings_service
from . import helpers as H

Q = dict(bid=100.0, ask=101.0, price=100.5)


def cycle(): return scheduler.run(time.time())


def many_pairs(n, ex_name="bybit"):
    """n pairs, each with one market on the same exchange, all watched. -> (exchange id, [market ids])"""
    ex = H.exchange(ex_name); ms = []
    for i in range(n):
        p = H.pair(f"C{i}", "USDT", [(ex.id, "spot", f"C{i}USDT", 10.0)]); H.watch(p.id, [ex.id]); ms.append(p.markets[0].id)
    return ex.id, ms


def stored(): 
    with tx() as c: return {r[0] for r in c.execute("SELECT pair_market_id FROM latest_quotes")}


# ---- the queue and the budget
def test_every_market_is_fetched_when_the_budget_allows(fakes):
    _, ms = many_pairs(3)
    for i in range(3): fakes["bybit"].quotes[f"C{i}USDT"] = dict(Q)
    out = cycle(); assert (out["markets"], out["queued"], out["deferred"]) == (3, 3, 0) and stored() == set(ms)
    assert scheduler.status()["venues"]["bybit"]["used"] == 3


def test_what_does_not_fit_the_budget_waits_and_goes_first_next_cycle(fakes):
    _, ms = many_pairs(3)
    for i in range(3): fakes["bybit"].quotes[f"C{i}USDT"] = dict(Q)
    settings_service.update({"sched.bybit.rps": 0.2})                         # 0.2/s x 10 s cycle = 2 requests
    out = cycle(); assert (out["queued"], out["deferred"]) == (2, 1) and len(stored()) == 2
    waiting = ({*ms} - stored()).pop()
    out = cycle(); assert (out["queued"], out["deferred"]) == (2, 1) and waiting in stored()         # never-fetched goes first: all three have a quote after two cycles
    assert stored() == set(ms)


def test_the_stalest_quote_is_fetched_first(fakes):
    _, ms = many_pairs(3)
    for i in range(3): fakes["bybit"].quotes[f"C{i}USDT"] = dict(Q)
    cycle(); settings_service.update({"sched.bybit.rps": 0.1})                 # one request per cycle from now on
    for n, mid in enumerate(ms): memory.quote_ok(mid, 1000 * (n + 1))        # ms[0] is the oldest
    fakes["bybit"].calls.clear(); cycle()
    assert fakes["bybit"].calls == [("fetch", "C0USDT")]


def test_a_fetch_costs_calls_per_fetch_requests(fakes):
    _, ms = many_pairs(2, "jupiter")
    for i in range(2): fakes["jupiter"].quotes[f"C{i}USDT"] = dict(Q)
    fakes["jupiter"].calls_per_fetch = 3; settings_service.update({"sched.jupiter.rps": 0.3})        # 3 requests per cycle = one Jupiter market
    out = cycle(); assert (out["queued"], out["deferred"]) == (1, 1) and scheduler.status()["venues"]["jupiter"] == dict(used=3, left=0)


def test_the_two_legs_of_a_pair_on_one_exchange_are_one_queue_item(fakes):
    ex = H.exchange("bybit"); p = H.pair("BTC", "USDT", [(ex.id, "spot", "BTCUSDT", 10.0), (ex.id, "perp", "BTCPERP", 5.5)]); H.watch(p.id, [ex.id])
    fakes["bybit"].quotes.update(BTCUSDT=dict(Q), BTCPERP=dict(Q)); settings_service.update({"sched.bybit.rps": 0.2})      # budget 2: both legs fit, or neither
    out = cycle(); assert (out["queued"], out["deferred"]) == (2, 0)
    settings_service.update({"sched.bybit.rps": 0.1}); out = cycle()                                                     # budget 1 < 2 legs: the pair waits as a whole
    assert (out["queued"], out["deferred"]) == (0, 2)


def test_an_exchange_without_budget_settings_is_unlimited(fakes, monkeypatch):
    lim = Limiter(); lim.begin(10); assert all(lim.take("nowhere") for _ in range(1000)) and lim.status()["nowhere"] == dict(used=1000, left=None)


# ---- batch exchanges, errors
def test_a_batch_exchange_is_fetched_with_one_call(fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); calls = []
    f = fakes["bybit"]; f.batch = True
    f.fetch_many = lambda ms: calls.append([m["id"] for m in ms]) or {m["id"]: dict(Q) for m in ms}
    ex = w["ex_a"]; p2 = H.pair("ETH", "USDT", [(ex, "spot", "ETHUSDT", 10.0)]); H.watch(p2.id, [ex]); fakes["binance"].quotes["BTCUSDT"] = dict(Q)
    out = cycle(); assert calls == [[w["m_a"], p2.markets[0].id]] and out["queued"] == 3 and scheduler.status()["venues"]["bybit"]["used"] == 1         # two markets, one budget unit
    assert len(stored()) == 3


def test_errors_live_in_memory_until_the_market_succeeds(fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); fakes["bybit"].quotes["BTCUSDT"] = ConnectionError("timeout"); fakes["binance"].quotes["BTCUSDT"] = dict(Q)
    cycle(); assert memory.errors() == {w["m_a"]: "ConnectionError: timeout"} and stored() == {w["m_b"]}
    fakes["bybit"].quotes["BTCUSDT"] = dict(Q); cycle(); assert memory.errors() == {}


def test_a_book_item_never_bypasses_the_exchange_budget(fakes):
    from backend.engine import memory
    from backend.service import BABooksService as books, BASettingsService as settings_service
    w = H.world(); memory.clear(); H.watch(w["pair"], [w["ex_a"]]); settings_service.update({"sched.bybit.rps": 0.1})   # the budget floor: one request per cycle
    books.market_book(w["m_a"], 3); out = scheduler.run(time.time())
    assert [c for c in fakes["bybit"].calls if c[0] == "book"] == [] and out["deferred"] >= 1          # the quote item spent the slot, the book waits
    settings_service.update({"sched.bybit.rps": 20}); scheduler.run(time.time())
    assert [c for c in fakes["bybit"].calls if c[0] == "book"]                                        # the budget is back: the book is fetched


def test_memory_follows_the_watchlist(fakes):
    memory.sync_markets([dict(id=1, exchange="bybit", pair_id=1), dict(id=2, exchange="bybit", pair_id=1)]); memory.quote_ok(1, 5000); memory.fail(2, "x")
    assert memory.last_quote_ms(1) == 5000 and memory.last_quote_ms(2) == 0 and memory.errors() == {2: "x"} and memory.status()["never_fetched"] == 1
    memory.sync_markets([dict(id=2, exchange="bybit", pair_id=1)]); assert memory.last_quote_ms(1) == 0 and memory.status()["markets"] == 1


def test_save_many_is_one_transaction_and_survives_a_deleted_market():
    w = H.world(); ts = H.now_ms()
    assert quotes.save_many([(w["m_a"], dict(Q)), (w["m_b"], dict(Q, bid_depth=2.0, ask_depth=3.0))], ts) == [] and stored() == {w["m_a"], w["m_b"]}
    assert quotes.save_many([(w["m_a"], dict(Q)), (999999, dict(Q))], ts + 1) == [999999]                 # one bad id: the others are still stored
    with tx() as c: assert c.execute("SELECT COUNT(*) FROM quote_history").fetchone()[0] == 3
    assert quotes.save_many([], ts) == []


@pytest.mark.parametrize("workers", [1, 4])
def test_parallel_runners_store_everything(fakes, workers):
    many_pairs(6)
    for i in range(6): fakes["bybit"].quotes[f"C{i}USDT"] = dict(Q)
    settings_service.update({"collector.workers": workers}); out = cycle(); assert out["queued"] == 6 and len(stored()) == 6


def test_the_venue_concurrency_cap_is_obeyed(fakes):
    many_pairs(6); active, peak, lock = [0], [0], threading.Lock()
    def fetch(m):
        with lock: active[0] += 1; peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        with lock: active[0] -= 1
        return dict(Q)
    fakes["bybit"].fetch = fetch; settings_service.update({"collector.workers": 6, "sched.bybit.concurrent": 2})
    cycle(); assert peak[0] == 2 and len(stored()) == 6


def test_resync_reloads_the_watched_markets(fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"]]); scheduler.resync()
    assert [m["id"] for m in scheduler.refresh()] == [w["m_a"]] and memory.status()["markets"] == 1


def test_watched_markets_carry_what_the_adapters_read(fakes):
    """`refresh()` must hand `fetch` the whole row an adapter reads: a CEX needs `api_base`, a DEX needs both token rows and its chain. They were
    missing once (the opportunities read model selected only `pair_markets.*`), so EVERY fetch failed with `KeyError: 'api_base'` and the collector
    stored nothing while the dashboard kept showing old quotes."""
    cex = H.exchange("bybit"); pc = H.pair("BTC", "USDT", [(cex.id, "spot", "BTCUSDT", 10.0)]); H.watch(pc.id, [cex.id])
    dex = H.exchange("jupiter", kind="dex"); pd = H.pair("SOL", "USDC", [(dex.id, "dex", "So11111111111111111111111111111111111111112", 0.0)]); H.watch(pd.id, [dex.id])
    by_ex = {m["exchange"]: m for m in scheduler.refresh()}
    assert by_ex["bybit"]["api_base"].startswith("https://api.bybit") and by_ex["bybit"]["market_symbol"] == "BTCUSDT"
    d = by_ex["jupiter"]
    assert d["api_base"] and d["chain"] == "solana" and d["base_symbol"] == "SOL" and d["quote_symbol"] == "USDC"
    assert d["base_address"] and d["base_decimals"] is not None and d["quote_address"] and d["quote_decimals"] is not None


# ---- the collector around it
def test_collector_state_carries_the_scheduler_and_overruns(fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"]]); fakes["bybit"].quotes["BTCUSDT"] = dict(Q)
    c = Collector(); c.run_cycle(); s = c.snapshot()
    assert s["overruns"] == 0 and s["queued"] == 1 and s["deferred"] == 0 and s["scheduler"]["markets"] == 1 and s["scheduler"]["venues"]["bybit"]["used"] == 1


# ---- the loop: fixed cadence, overruns
def test_pace_waits_only_the_rest_of_the_interval():
    c = Collector(); settings_service.update({"collector.enabled": True}); t0 = time.time()
    assert c._pace(t0 - 4.7, 5) is False                                       # the cycle took 4.7 s of a 5 s interval: about 0.3 s are left, not 5
    assert 0.2 < time.time() - t0 < 1.5


def test_pace_reports_an_overrun_and_does_not_wait(monkeypatch):
    c = Collector(); slept = []; monkeypatch.setattr(time, "sleep", lambda s: slept.append(s))
    assert c._pace(time.time() - 9.0, 5) is True and slept == []                # the cycle took 9 s of 5


def test_pace_ends_when_the_collector_is_stopped_or_switched_off(monkeypatch):
    c = Collector(); settings_service.update({"collector.enabled": True}); c._stop.set(); t0 = time.time()
    assert c._pace(time.time(), 5) is False and time.time() - t0 < 1            # stopped: no 5 s wait
    c._stop.clear(); settings_service.update({"collector.enabled": False}); t0 = time.time()
    assert c._pace(time.time(), 5) is False and time.time() - t0 < 1            # switched off: same


def test_the_loop_counts_overruns_and_runs_the_next_cycle_at_once(monkeypatch):
    settings_service.update({"collector.enabled": True}); c = Collector(); runs = []
    def run(): runs.append(1); c._stop.set() if len(runs) == 3 else None
    monkeypatch.setattr(c, "run_cycle", run); monkeypatch.setattr(c, "_pace", lambda began, interval: True)        # every cycle overruns
    c._loop(); assert len(runs) == 3 and c.state["overruns"] == 3


def test_a_failing_cycle_is_recorded_and_the_loop_goes_on(monkeypatch):
    settings_service.update({"collector.enabled": True}); c = Collector(); runs = []
    def run():
        runs.append(1)
        if len(runs) == 2: c._stop.set()
        raise RuntimeError("boom")
    monkeypatch.setattr(c, "run_cycle", run); monkeypatch.setattr(c, "_pace", lambda began, interval: False)
    c._loop(); assert len(runs) == 2 and c.errors[0] == "RuntimeError: boom"


# ---- database connection cap
def test_the_gate_blocks_at_the_limit_and_frees_a_slot_on_exit(monkeypatch):
    g = Gate(2); monkeypatch.setattr("backend.common.literals.BADatabaseLiterals.BADatabaseLiterals.GATE_WAIT_S", 0.2); order = []
    with g.hold():
        done = threading.Event()
        def other():
            with g.hold(): order.append("second"); done.wait(1)
        t = threading.Thread(target=other); t.start(); time.sleep(0.05)
        assert g.status() == dict(limit=2, used=2)
        def third():
            try:
                with g.hold(): order.append("third")
            except RuntimeError as e: order.append(str(e))
        t3 = threading.Thread(target=third); t3.start(); t3.join()
        assert order[-1] == "all 2 database connections are in use"
        done.set(); t.join()
    assert g.status() == dict(limit=2, used=0)


def test_a_nested_hold_in_the_same_thread_takes_no_second_slot():
    g = Gate(1)
    with g.hold():
        with g.hold(): assert g.status()["used"] == 1
    assert g.status()["used"] == 0
    g.set_limit(0); assert g.status()["limit"] == 1                           # never below 1


def test_the_setting_resizes_the_real_gate():
    settings_service.update({"db.max_connections": 7}); assert db.connections()["limit"] == 7
    settings_service.update({"db.max_connections": 20}); assert db.connections()["limit"] == 20
    from backend.service import BADatabaseService as database


# ---- quote age
def test_a_quote_older_than_the_limit_is_shown_but_not_used_for_gaps(fakes):
    w = H.world(); H.watch(w["pair"], [w["ex_a"], w["ex_b"]]); now = H.now_ms()
    quotes.save_quote(w["m_a"], bid=100.0, ask=100.0, price=100.0, ts=now); quotes.save_quote(w["m_b"], bid=110.0, ask=111.0, price=110.5, ts=now)
    v = dashboard.watch_view(1)[0]; assert [m["stale"] for m in v["markets"]] == [False, False] and v["routes"]
    with tx() as c: c.execute("UPDATE latest_quotes SET fetched_at=? WHERE pair_market_id=?", (now - 120_000, w["m_b"]))
    v = dashboard.watch_view(1)[0]; assert {m["id"]: m["stale"] for m in v["markets"]} == {w["m_a"]: False, w["m_b"]: True} and v["routes"] == [] and v["best"] is None
    settings_service.update({"collector.max_quote_age_s": 0}); assert dashboard.watch_view(1)[0]["routes"]            # 0 = no limit
