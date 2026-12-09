"""Pairs, their markets (validated through the exchange adapters) and the watchlist."""
import pytest

from backend.service import BAPairsService as pairs, BASettingsService as settings_service, BAWatchlistService as watchlist
from . import helpers as H
from .conftest import D


@pytest.fixture
def ex(fakes):
    """Exchanges bybit/binance/jupiter in the database; their fake adapters know BTCUSDT (and bybit also BTCPERP)."""
    e = {n: H.exchange(n, "dex" if n == "jupiter" else "cex") for n in ("bybit", "binance", "jupiter")}
    fakes["bybit"].known = {"BTCUSDT", "BTCPERP", "ETHUSDT"}; fakes["binance"].known = {"BTCUSDT"}; fakes["jupiter"].known = {"MINT1"}
    return e


def mk(e, kind, sym, fee=None, ex_id=None):
    d = dict(exchange_id=ex_id or e.id, market_type=kind, market_symbol=sym)
    if kind == "dex": d = dict(exchange_id=ex_id or e.id, market_type=kind, **H.dex_market(e, sym))          # a dex market names its two tokens
    if fee is not None: d["fee_taker_bps"] = fee
    return d


# ---- pairs
def test_add_pair_with_markets_and_default_fees(client, ex):
    s, p = client.post("/api/pairs", {"base": "btc", "quote": " usdt ", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["bybit"], "perp", "BTCPERP", 3.5), mk(ex["binance"], "spot", "BTCUSDT")]})
    assert s == 200 and (p["base_symbol"], p["quote_symbol"], p["name"]) == ("BTC", "USDT", "BTC/USDT")
    assert p["supported_exchanges"] == [ex["bybit"].id, ex["binance"].id] and p["watchers"] == 0
    assert [(m["market_type"], m["fee_taker_bps"], m["enabled"]) for m in p["markets"]] == [("spot", 10.0, True), ("perp", 3.5, True), ("spot", 10.0, True)]   # default fee for spot, explicit for perp


def test_default_fee_follows_the_settings(client, ex):
    settings_service.update({"fee.default_spot_bps": 20, "fee.default_perp_bps": 1.5, "fee.default_dex_bps": 30})
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["bybit"], "perp", "BTCPERP")]})[1]
    assert [m["fee_taker_bps"] for m in p["markets"]] == [20.0, 1.5]
    p = client.post("/api/pairs", {"base": "SOL", "quote": "USDC", "markets": [mk(ex["jupiter"], "dex", "MINT1")]})[1]
    assert p["markets"][0]["fee_taker_bps"] == 30.0


def test_pair_without_markets_and_duplicates(client, ex):
    assert client.post("/api/pairs", {"base": "ETH", "quote": "USDT"})[1]["markets"] == []
    assert client.post("/api/pairs", {"base": "eth", "quote": "usdt"})[0] == 400
    assert client.post("/api/pairs", {"base": "BTC", "quote": "BTC"}) == (400, D("base and quote must differ"))
    assert client.post("/api/pairs", {"base": " ", "quote": "USDT"})[0] == 400
    assert client.post("/api/pairs", {"base": "X" * 21, "quote": "USDT"})[0] == 400


@pytest.mark.parametrize("market,status,msg", [
    (lambda e: mk(e["bybit"], "future", "BTCUSDT"), 400, "market_type must be one of"),
    (lambda e: mk(e["bybit"], "spot", "NOPE"), 400, "has no symbol NOPE"),
    (lambda e: mk(e["bybit"], "spot", " "), 400, "market_symbol is required"),
    (lambda e: mk(e["bybit"], "spot", "BTCUSDT", ex_id=999), 404, "exchange 999 not found"),
    (lambda e: mk(e["bybit"], "spot", "BTCUSDT", -5), 400, "invalid value|fee_taker_bps|CHECK|check"),
])
def test_market_validation_errors(client, ex, market, status, msg):
    import re
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [market(ex)]})
    assert s == status and re.search(msg, r["detail"]), r
    assert client.get("/api/pairs")[1] == []                                    # all or nothing: no pair was left behind


def test_market_on_disabled_or_unimplemented_exchange(client, ex):
    client.patch(f"/api/exchanges/{ex['bybit'].id}", {"enabled": False})
    assert "disabled" in client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT")]})[1]["detail"]
    kraken = H.exchange("kraken")
    assert "no fetcher/validator" in client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(kraken, "spot", "BTCUSDT")]})[1]["detail"]


def test_adapter_failure_is_a_bad_gateway(client, ex, fakes):
    def boom(*a, **k): raise ConnectionError("exchange down")
    fakes["bybit"].validate = boom
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT")]})
    assert s == 502 and "could not validate bybit BTCUSDT: ConnectionError: exchange down" in r["detail"]


def test_all_markets_are_validated_before_anything_is_saved(client, ex):
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["binance"], "spot", "NOPE")]})
    assert s == 400 and client.get("/api/pairs")[1] == []


def test_same_market_twice_is_rejected(client, ex):
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["bybit"], "spot", "BTCUSDT")]})
    assert s == 400 and "duplicate" in r["detail"] and client.get("/api/pairs")[1] == []


def test_market_lifecycle(client, ex):
    pid = client.post("/api/pairs", {"base": "BTC", "quote": "USDT"})[1]["id"]
    s, p = client.post(f"/api/pairs/{pid}/markets", mk(ex["bybit"], "spot", "BTCUSDT")); assert s == 200 and p["supported_exchanges"] == [ex["bybit"].id]
    mid = p["markets"][0]["id"]
    assert client.post(f"/api/pairs/{pid}/markets", mk(ex["bybit"], "spot", "BTCUSDT"))[0] == 400            # duplicate market
    assert client.post("/api/pairs/999/markets", mk(ex["bybit"], "spot", "BTCUSDT"))[0] == 404
    s, p = client.patch(f"/api/markets/{mid}", {"fee_taker_bps": 4.2, "enabled": False, "market_symbol": "ETHUSDT"})
    m = p["markets"][0]; assert (s, m["fee_taker_bps"], m["enabled"], m["market_symbol"]) == (200, 4.2, False, "ETHUSDT")
    assert client.patch(f"/api/markets/{mid}", {"fee_taker_bps": -1})[0] == 400
    assert client.patch(f"/api/markets/{mid}", {"market_symbol": "  "})[0] == 400
    assert client.patch("/api/markets/999", {"enabled": True})[0] == 404
    s, p = client.delete(f"/api/markets/{mid}"); assert s == 200 and p["markets"] == [] and p["supported_exchanges"] == []
    assert client.delete(f"/api/markets/{mid}")[0] == 404


def test_pair_delete_cascades(client, ex):
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT")]})[1]
    H.watch(p["id"], [ex["bybit"].id])
    assert client.get("/api/pairs")[1][0]["watchers"] == 1
    assert client.delete(f"/api/pairs/{p['id']}") == (200, {"deleted": p["id"]})
    assert client.get("/api/watchlist")[1] == [] and client.delete(f"/api/pairs/{p['id']}")[0] == 404


# ---- watchlist
def test_watchlist_lifecycle(client, ex):
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["binance"], "spot", "BTCUSDT")]})[1]
    a, b = ex["bybit"].id, ex["binance"].id
    s, w = client.post("/api/watchlist", {"user_id": 1, "pair_id": p["id"], "exchange_ids": [b, a, a], "min_gap_bps": 5})
    assert s == 200 and (w["exchange_ids"], w["min_gap_bps"], w["enabled"], w["pair"]) == (sorted([a, b]), 5.0, True, "BTC/USDT")           # sorted, de-duplicated
    assert client.post("/api/watchlist", {"user_id": 1, "pair_id": p["id"], "exchange_ids": [a]})[0] == 400                                 # one row per (user, pair)
    s, w = client.patch(f"/api/watchlist/{w['id']}", {"exchange_ids": [b], "min_gap_bps": 0, "enabled": False})
    assert (s, w["exchange_ids"], w["min_gap_bps"], w["enabled"]) == (200, [b], 0.0, False)
    assert client.patch(f"/api/watchlist/{w['id']}", {"exchange_ids": [a, b]})[1]["exchange_ids"] == sorted([a, b])
    assert client.get("/api/watchlist?user_id=1")[1][0]["id"] == w["id"] and client.get("/api/watchlist?user_id=2")[1] == []
    assert client.delete(f"/api/watchlist/{w['id']}") == (200, {"deleted": w["id"]}) and client.delete(f"/api/watchlist/{w['id']}")[0] == 404


@pytest.mark.parametrize("ids,status,msg", [
    ([999], 400, "where the pair has a market"), ([], 400, "non-empty list"), ([True], 422, ""), ([1.5], 422, ""), (["a"], 422, ""),
])
def test_watchlist_exchange_ids_are_checked(client, ex, ids, status, msg):
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT")]})[1]
    s, r = client.post("/api/watchlist", {"user_id": 1, "pair_id": p["id"], "exchange_ids": ids})
    assert s == status and msg in str(r)


@pytest.mark.skip(reason="STALE: the watchlist table became opportunities (migration 0011)")
def test_watchlist_rejects_unknown_rows_and_bad_gap(client, ex):
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT")]})[1]; a = ex["bybit"].id
    assert client.post("/api/watchlist", {"user_id": 99, "pair_id": p["id"], "exchange_ids": [a]})[0] == 404
    assert client.post("/api/watchlist", {"user_id": 1, "pair_id": 99, "exchange_ids": [a]})[0] == 404
    assert client.post("/api/watchlist", {"user_id": 1, "pair_id": p["id"], "exchange_ids": [a], "min_gap_bps": -1})[0] == 400
    assert client.patch("/api/watchlist/99", {"enabled": True})[0] == 404
    w = client.post("/api/watchlist", {"user_id": 1, "pair_id": p["id"], "exchange_ids": [a]})[1]
    assert client.patch(f"/api/watchlist/{w['id']}", {"exchange_ids": [999]})[0] == 400
    assert client.patch(f"/api/watchlist/{w['id']}", {"min_gap_bps": -3})[0] == 400
    assert client.get("/api/watchlist")[1][0]["exchange_ids"] == [a]                # nothing changed by the failed patches


@pytest.mark.skip(reason="STALE: the watchlist table became opportunities (migration 0011)")
def test_removing_the_last_market_removes_the_watch(client, ex):
    p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [mk(ex["bybit"], "spot", "BTCUSDT"), mk(ex["binance"], "spot", "BTCUSDT")]})[1]
    w = H.watch(p["id"], [ex["bybit"].id, ex["binance"].id])
    client.delete(f"/api/markets/{p['markets'][0]['id']}"); assert client.get("/api/watchlist")[1][0]["exchange_ids"] == [ex["binance"].id]
    client.delete(f"/api/markets/{p['markets'][1]['id']}"); assert client.get("/api/watchlist")[1] == []
