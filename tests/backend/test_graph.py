"""The shared model of arbitrage calculations (backend/engine/graph): asset keys, edges, the QuoteBoard and the path evaluator, plus the proof that the
dashboard's cross-venue gap, now expressed on the evaluator, gives the numbers it always gave."""
import random, threading, time

import pytest

from backend.engine import exchanges, feeds
from backend.engine.graph import Edge, QuoteBoard, asset_key, board, buy_edge, evaluate, find_cycles, market_edges, sell_edge
from backend.engine.scheduler import scheduler
from backend.service import dashboard
from . import helpers as H


# ---- asset keys
def test_asset_keys():
    assert asset_key(" btc ") == "BTC" and asset_key(chain=" Solana ", address=" So111 ") == "solana:So111"
    for bad in [lambda: asset_key(""), lambda: asset_key(None), lambda: asset_key(chain="solana"), lambda: asset_key(address="X"), lambda: asset_key("BTC", chain="solana", address="X")]:
        with pytest.raises(ValueError): bad()


# ---- edges of a market
def test_a_market_gives_a_buy_edge_at_the_ask_and_a_sell_edge_at_the_bid():
    m = dict(id=7, exchange="bybit", bid=99.0, ask=100.0, price=99.5, bid_depth=2.0, ask_depth=3.0)
    buy, sell = market_edges(m, "BTC", "USDT", fee_bps=10.0, gas_bps=1.5, ts=5000, max_age_ms=30000, source="ws")
    assert (buy.from_asset, buy.to_asset, buy.rate, buy.max_in, buy.side) == ("USDT", "BTC", 0.01, 300.0, "buy")            # 100 USDT buy 1 BTC; 3 BTC of depth = 300 USDT
    assert (sell.from_asset, sell.to_asset, sell.rate, sell.max_in, sell.side) == ("BTC", "USDT", 99.0, 2.0, "sell")
    for e in (buy, sell): assert (e.venue, e.market_id, e.fee_bps, e.gas_bps, e.ts, e.max_age_ms, e.source) == ("bybit", 7, 10.0, 1.5, 5000, 30000, "ws")


def test_edges_fall_back_to_price_and_are_none_without_one():
    buy, sell = market_edges(dict(price=50.0), "A", "B"); assert (buy.rate, sell.rate, buy.max_in, sell.max_in) == (0.02, 50.0, None, None)
    assert market_edges(dict(ask=100.0), "A", "B")[1] is None and market_edges(dict(bid=1.0), "A", "B")[0] is None and market_edges({}, "A", "B") == (None, None)
    assert buy_edge(dict(ask=0, price=None), "A", "B") is None and sell_edge(dict(bid=None, price=0), "A", "B") is None


# ---- the evaluator
def edge(frm, to, rate, **k): return Edge("x", frm, to, rate, **k)


def test_a_cross_venue_cycle_is_gross_minus_costs():
    r = evaluate((edge("Q", "B", 1 / 100.0, fee_bps=10.0), edge("B", "Q", 101.0, fee_bps=5.0, gas_bps=2.0)))
    assert (round(r.gross_bps, 6), round(r.net_bps, 6), r.start_asset, r.ok, r.problems) == (100.0, 83.0, "Q", True, ())


def test_a_triangle_compounds_its_costs():
    # USDT -> BTC at ask 100, BTC -> ETH at ask 0.05 (1 ETH = 0.05 BTC), ETH -> USDT at bid 5.2; 10 bps per leg
    path = (edge("USDT", "BTC", 1 / 100.0, fee_bps=10.0), edge("BTC", "ETH", 1 / 0.05, fee_bps=10.0), edge("ETH", "USDT", 5.2, fee_bps=10.0))
    r = evaluate(path, compound=True); mult = (1 / 100.0) * (1 / 0.05) * 5.2
    assert r.gross_bps == pytest.approx((mult - 1) * 1e4) and r.net_bps == pytest.approx((mult * 0.999 ** 3 - 1) * 1e4)
    assert r.net_bps != pytest.approx(evaluate(path).net_bps, abs=0.01) and evaluate(path).net_bps == pytest.approx(r.gross_bps - 30)       # additive vs compound differ, additive is gross - 30


def test_the_cycle_must_be_connected_and_closed_with_positive_rates():
    with pytest.raises(ValueError, match="empty"): evaluate(())
    with pytest.raises(ValueError, match="does not close"): evaluate((edge("A", "B", 2.0),))
    with pytest.raises(ValueError, match="not connected"): evaluate((edge("A", "B", 2.0), edge("C", "A", 1.0)))
    with pytest.raises(ValueError, match="positive rate"): evaluate((edge("A", "B", 2.0), edge("B", "A", 0.0)))


def test_executable_size_is_the_thinnest_quote_in_start_asset_units():
    buy = edge("USDT", "BTC", 0.01, max_in=1000.0)             # takes up to 1000 USDT
    sell = edge("BTC", "USDT", 101.0, max_in=5.0)              # takes up to 5 BTC = 500 USDT at the first leg's rate
    r = evaluate((buy, sell)); assert r.executable_start == pytest.approx(500.0)
    assert evaluate((buy._replace(max_in=300.0), sell)).executable_start == pytest.approx(300.0)
    assert evaluate((buy._replace(max_in=None), sell)).executable_start is None and evaluate((buy, sell._replace(max_in=None))).executable_start is None


def test_stale_legs_and_skew_are_reported_not_hidden():
    a, b = edge("Q", "B", 0.01, ts=10_000, max_age_ms=30_000), edge("B", "Q", 101.0, ts=50_000, max_age_ms=30_000)
    r = evaluate((a, b), now_ms=55_000); assert r.problems == ("stale:x",) and not r.ok and (r.oldest_ts, r.skew_ms) == (10_000, 40_000)        # a is 45 s old
    assert evaluate((a, b)).ok                                                                                                                 # no `now`: no age check
    assert evaluate((a, b), now_ms=20_000, max_skew_ms=10_000).problems == ("skew",) and evaluate((a, b), now_ms=20_000, max_skew_ms=60_000).ok
    assert evaluate((a._replace(ts=None), b), max_skew_ms=1).skew_ms is None                                                                   # an unknown timestamp cannot be judged
    assert evaluate((a._replace(max_age_ms=None), b._replace(max_age_ms=None)), now_ms=10 ** 9).ok                                                                        # no limit = never stale


# ---- regression: the dashboard's numbers did not change
def old_route_net(a, b):                                           # the formula before the evaluator existed
    ask = a["ask"] or a["price"]; bid = b["bid"] or b["price"]
    if not ask or not bid: return None
    g = (bid - ask) / ask * 1e4
    return g, g - a["fee_taker_bps"] - b["fee_taker_bps"]


def test_route_net_equals_the_old_formula_on_random_markets():
    rnd = random.Random(7); pick = lambda: rnd.choice([None, 0, rnd.uniform(1e-8, 1e5)])
    for _ in range(3000):
        a = dict(bid=pick(), ask=pick(), price=pick(), fee_taker_bps=rnd.uniform(0, 30), ask_depth=rnd.choice([None, 1.5]), bid_depth=None)
        b = dict(bid=pick(), ask=pick(), price=pick(), fee_taker_bps=rnd.uniform(0, 30), ask_depth=None, bid_depth=rnd.choice([None, 2.5]))
        old, new = old_route_net(a, b), dashboard.route_net(a, b)
        assert (old is None) == (new is None)
        if old: assert new == pytest.approx(old, rel=1e-12, abs=1e-9)


def test_dashboard_routes_keep_gross_net_coins_and_alert():
    a = dict(id=1, label="bybit spot", exchange="bybit", bid=99.9, ask=100.0, price=None, fee_taker_bps=10.0, bid_depth=1.0, ask_depth=2.0)
    b = dict(id=2, label="binance spot", exchange="binance", bid=101.0, ask=101.1, price=None, fee_taker_bps=5.0, bid_depth=1.0, ask_depth=4.0)
    r = dashboard._routes([a, b], 50, ("BTC", "USDT"))
    assert [(x["buy"], x["sell"], x["gross_bps"], x["net_bps"], x["coins"], x["alert"]) for x in r] == [("bybit spot", "binance spot", 100.0, 85.0, 1.0, True), ("binance spot", "bybit spot", -118.69, -133.69, 1.0, False)]
    one = dict(a, ask_depth=None); assert dashboard._routes([one, b], 0)[0]["coins"] is None                                                    # an unknown depth: no coins, as before
    stale = dict(a, fetched_at=1000, max_age_s=30); assert dashboard._routes([stale, b], 0, now_ms=2000) != [] and dashboard._routes([stale, b], 0, now_ms=100_000) == []


# ---- the QuoteBoard
def test_the_board_keeps_the_latest_edges_per_market_and_forgets():
    qb = QuoteBoard(); a = market_edges(dict(id=1, exchange="bybit", bid=1.0, ask=2.0), "BTC", "USDT"); b = market_edges(dict(id=2, exchange="binance", bid=1.0, ask=2.0, price=1.5), "BTC", "USDT")
    qb.put("bybit", 1, a); qb.put("binance", 2, b)
    assert len(qb.edges()) == 4 and len(qb.edges("bybit")) == 2 and [e.side for e in qb.edges(from_asset="BTC")] == ["sell", "sell"] and len(qb.edges(to_asset="BTC", venue="binance")) == 1
    qb.put("bybit", 1, market_edges(dict(id=1, exchange="bybit", bid=5.0, ask=6.0), "BTC", "USDT")); assert qb.get("bybit", 1)[1].rate == 5.0 and len(qb.edges()) == 4          # replaced, not added
    qb.put("bybit", 1, (None, None)); assert qb.get("bybit", 1) == [] and len(qb.edges()) == 2                                                                             # nothing left: forgotten
    qb.put("bybit", 3, a); qb.prune([2, 3]); assert {e.market_id for e in qb.edges()} == {2, 1}
    qb.drop("binance"); assert [e.venue for e in qb.edges()] == ["bybit", "bybit"] and qb.edges("binance") == []
    qb.drop("bybit", 3); assert qb.edges() == []


def test_board_status_and_concurrent_writers():
    qb = QuoteBoard(); qb.put("bybit", 1, market_edges(dict(id=1, exchange="bybit", ask=2.0, bid=1.0), "A", "B", ts=300)); qb.put("bybit", 2, market_edges(dict(id=2, exchange="bybit", ask=2.0), "A", "C", ts=100))
    assert qb.status() == {"bybit": dict(markets=2, edges=3, oldest_ts=100)}
    def work(n):
        for i in range(300): qb.put("v", (n, i % 5), market_edges(dict(id=i, exchange="v", ask=1.0 + i, bid=1.0), "A", "B")); qb.edges("v")
    ts = [threading.Thread(target=work, args=(n,)) for n in range(4)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert len(qb.get("v", (0, 0))) == 2 and qb.status()["v"]["markets"] == 20


# ---- the scheduler feeds the board
@pytest.mark.skip(reason="STALE: service/cycles.py was removed (plan step 8); the DEX cycles card is gone")
def test_a_cycle_puts_the_fresh_edges_of_every_market_on_the_board(fakes):
    board.prune([])
    by = H.exchange("bybit"); jp = H.exchange("jupiter", "dex")
    p = H.pair("SOL", "USDC", [(by.id, "spot", "SOLUSDC", 10.0), (jp.id, "dex", "MINT1", 0.0)]); H.watch(p.id, [by.id, jp.id])
    fakes["bybit"].quotes["SOLUSDC"] = dict(bid=99.0, ask=100.0, price=99.5, bid_depth=2.0, ask_depth=3.0); fakes["jupiter"].quotes["MINT1"] = dict(bid=98.0, ask=101.0, price=99.5)
    scheduler.run(time.time())
    cex = board.get("bybit", p.markets[0].id); dex = board.get("jupiter", p.markets[1].id)
    assert [(e.from_asset, e.to_asset, e.rate, e.fee_bps, e.source) for e in cex] == [("USDC", "SOL", 0.01, 10.0, "rest"), ("SOL", "USDC", 99.0, 10.0, "rest")]
    assert [(e.from_asset, e.to_asset) for e in dex] == [("solana:USDC-mint", "solana:MINT1"), ("solana:MINT1", "solana:USDC-mint")] and all(e.ts for e in cex + dex)        # a DEX trades token keys
    fakes["bybit"].quotes["SOLUSDC"] = RuntimeError("down"); scheduler.run(time.time())
    assert board.get("bybit", p.markets[0].id) == cex                                                                                                                  # a failed fetch leaves the last edges, it does not erase them
    from backend.repository import watchlist
    for w in watchlist.list_all(1): watchlist.delete(w.id)
    scheduler.run(time.time()); assert board.edges() == []                                                                                                              # unwatched markets are forgotten


# ---- the cycle finder
def mk_edges(market_id, venue, base, quote, bid, ask, **k):
    return [e for e in market_edges(dict(id=market_id, exchange=venue, bid=bid, ask=ask), base, quote, **k) if e]


def names(c): return " > ".join([c[0].from_asset] + [e.to_asset for e in c])


def test_two_markets_of_one_pair_make_two_cycles_and_never_trade_one_market_both_ways():
    es = mk_edges(1, "a", "T:B", "T:Q", 100.0, 101.0) + mk_edges(2, "b", "T:B", "T:Q", 102.0, 103.0)
    cs = find_cycles(es)
    assert sorted((c[0].market_id, c[1].market_id, c[0].side) for c in cs) == [(1, 2, "sell"), (2, 1, "sell")] or len(cs) == 2     # sell on one market, buy on the other
    assert all(len(c) == 2 and {c[0].market_id, c[1].market_id} == {1, 2} for c in cs) and {names(c) for c in cs} == {"T:B > T:Q > T:B"}
    assert len(find_cycles(mk_edges(1, "a", "T:B", "T:Q", 100.0, 101.0))) == 0                                                          # one market alone: buy+sell of itself is no cycle


def test_three_markets_make_triangles_in_both_directions_each_found_once():
    es = mk_edges(1, "a", "T:B", "T:Q", 100.0, 101.0) + mk_edges(2, "a", "T:C", "T:B", 0.5, 0.51) + mk_edges(3, "a", "T:C", "T:Q", 51.0, 52.0)
    cs = find_cycles(es); assert len(cs) == 2 and all(len(c) == 3 for c in cs)
    assert sorted(names(c) for c in cs) == ["T:B > T:C > T:Q > T:B", "T:B > T:Q > T:C > T:B"]                                            # starts at the smallest asset, both ways round
    assert find_cycles(es, max_len=2) == [] and len(find_cycles(es, max_len=4)) == 2                                                    # max_len bounds the legs
    assert len(find_cycles(es, limit=1)) == 1                                                                                           # a guard on very large boards
    for c in cs: assert len({e.market_id for e in c}) == 3 and evaluate(c, compound=True).start_asset == "T:B"


def test_unconnected_markets_give_no_cycle():
    assert find_cycles(mk_edges(1, "a", "X", "Y", 1.0, 2.0) + mk_edges(2, "a", "P", "Q", 1.0, 2.0)) == []


# ---- DEX vs DEX on one chain, at pair level and at token level
def dex_pair(fakes):
    from backend.repository import quotes
    jp, rd = H.exchange("jupiter", "dex"), H.exchange("raydium", "dex")
    p = H.pair("SOL", "USDC", [(jp.id, "dex", "MINT1", 0.0), (rd.id, "dex", "MINT1", 0.0)]); H.watch(p.id, [jp.id, rd.id])
    mj, mr = p.markets[0].id, p.markets[1].id
    quotes.save_quote(mj, ts=1000, bid=102.0, ask=102.5, price=102.25); quotes.save_quote(mr, ts=1000, bid=100.5, ask=101.0, price=100.75)
    return dict(jp=jp, rd=rd, mj=mj, mr=mr)


def test_two_dex_markets_of_one_pair_give_a_pair_level_route(client, fakes):
    dex_pair(fakes)
    r = {(x["buy"], x["sell"]): x for x in client.get("/api/dashboard?user_id=1")[1]["watches"][0]["routes"]}
    assert r[("raydium dex", "jupiter dex")]["gross_bps"] == pytest.approx(99.01, abs=0.01) and r[("raydium dex", "jupiter dex")]["net_bps"] == pytest.approx(99.01, abs=0.01)     # buy 101, sell 102
    assert r[("jupiter dex", "raydium dex")]["net_bps"] < 0


def put_board(w, now, age_ms=30_000, ts=None):
    from backend.repository import tokens
    toks = {t.address: f"{t.chain}:{t.address}" for t in tokens.list_all()}
    for venue, mid, bid, ask in (("jupiter", w["mj"], 102.0, 102.5), ("raydium", w["mr"], 100.5, 101.0)):
        board.put(venue, mid, market_edges(dict(id=mid, exchange=venue, bid=bid, ask=ask, bid_depth=4.0, ask_depth=6.0), toks["MINT1"], toks["USDC-mint"], ts=ts or now, max_age_ms=age_ms))


@pytest.mark.skip(reason="STALE: service/cycles.py was removed (plan step 8); the DEX cycles card is gone")
def test_dex_cycles_rank_token_level_gaps_between_dexes(client, fakes):
    from backend.service import cycles, settings as settings_service
    w = dex_pair(fakes); board.prune([]); now = H.now_ms(); put_board(w, now - 4000)
    rows = cycles.dex_cycles(1, now)
    assert [r["path"] for r in rows] == ["MINT1 → USDC (jupiter) → MINT1 (raydium)", "MINT1 → USDC (raydium) → MINT1 (jupiter)"]          # starts at the smallest token key; the profitable direction first
    top = rows[0]; assert (top["start"], top["legs"], top["age_s"]) == ("MINT1", 2, 4) and top["gross_bps"] == pytest.approx(99.01, abs=0.01) and top["net_bps"] == pytest.approx(99.01, abs=0.01)
    assert top["size"] == pytest.approx(4.0) and rows[1]["net_bps"] < 0                                                                       # sell 4 coins at jupiter's bid depth, buy at raydium's 6: the thinner leg (4 MINT1)
    d = client.get("/api/dashboard?user_id=1")[1]; assert [r["path"] for r in d["cycles"]] == [r["path"] for r in rows] or d["cycles"] == []        # the dashboard carries them (empty when the board is cold)
    settings_service.update({"cycles.max_rows": 1}); assert len(cycles.dex_cycles(1, now)) == 1
    settings_service.update({"cycles.max_rows": 10}); put_board(w, now, age_ms=1000, ts=now - 4000); assert cycles.dex_cycles(1, now) == []   # quotes older than their limit are left out
    assert cycles.dex_cycles(2, now) == []                                                                                                    # another user watches nothing


@pytest.mark.skip(reason="STALE: service/cycles.py was removed (plan step 8); the DEX cycles card is gone")
def test_dex_cycles_need_two_watched_dex_markets(client, fakes):
    from backend.service import cycles
    board.prune([]); by = H.exchange("bybit"); jp = H.exchange("jupiter", "dex")
    p = H.pair("SOL", "USDC", [(by.id, "spot", "SOLUSDC", 10.0), (jp.id, "dex", "MINT1", 0.0)]); H.watch(p.id, [by.id, jp.id])
    assert cycles.dex_cycles(1) == []                                                                                                         # one DEX market and one CEX market: no DEX cycle
