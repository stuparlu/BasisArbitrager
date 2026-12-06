"""Exchange adapters against mocked HTTP: parsing, validation, retries, and the settings they obey. Nothing here touches the network."""
import hashlib, hmac
from types import SimpleNamespace as NS

import pytest
import requests

from backend.engine.exchanges.common import http as http_mod
from backend.engine.exchanges.binance import Binance
from backend.engine.exchanges.bybit import Bybit
from backend.engine.exchanges.jupiter import Jupiter
from backend.service import settings as settings_service


class Resp:
    def __init__(self, status=200, body=None): self.status_code, self._body = status, body if body is not None else {}
    def json(self): return self._body
    def raise_for_status(self):
        if self.status_code >= 400: raise requests.HTTPError(f"{self.status_code} error")


class Net:
    """Replaces requests.get. `routes`: list of (url-substring, handler | Resp | list of Resp). Records every call."""
    def __init__(self): self.routes, self.calls, self.sleeps = [], [], []
    def on(self, part, answer): self.routes.append([part, answer]); return self
    def __call__(self, url, params=None, timeout=None, headers=None, **kw):
        self.calls.append(dict(url=url, params=dict(params or {}), timeout=timeout, headers=headers))
        for r in self.routes:
            if r[0] in url:
                a = r[1]
                if isinstance(a, list): a = a.pop(0) if len(a) > 1 else a[0]
                return a(url, params or {}) if callable(a) else a
        raise AssertionError(f"unexpected request {url}")


@pytest.fixture
def net(monkeypatch):
    n = Net(); monkeypatch.setattr(requests, "get", n); monkeypatch.setattr("time.sleep", lambda s: n.sleeps.append(s)); return n


# ---- http.get_json
def test_get_json_returns_the_body_and_uses_the_timeout_setting(net):
    net.on("/x", Resp(200, {"a": 1})); settings_service.update({"http.timeout_s": 7})
    assert http_mod.get_json("https://h/x", q=1) == {"a": 1} and net.calls[0]["timeout"] == 7 and net.calls[0]["params"] == {"q": 1}


def test_get_json_retries_429_with_growing_backoff(net):
    net.on("/x", [Resp(429), Resp(429), Resp(200, {"ok": True})])
    assert http_mod.get_json("https://h/x") == {"ok": True} and net.sleeps == [2.0, 4.0] and len(net.calls) == 3          # step 2 s x attempt number
    net.calls.clear(); net.sleeps.clear(); net.routes.clear(); net.on("/x", Resp(429))
    settings_service.update({"http.max_attempts": 2, "http.backoff_s": 0.5})
    with pytest.raises(requests.HTTPError): http_mod.get_json("https://h/x")
    assert len(net.calls) == 2 and net.sleeps == [0.5, 1.0]                                                              # the settings are obeyed


def test_get_json_does_not_retry_other_errors(net):
    net.on("/x", Resp(500))
    with pytest.raises(requests.HTTPError): http_mod.get_json("https://h/x")
    assert len(net.calls) == 1 and net.sleeps == []


# ---- bybit
def bybit_book(bids, asks): return Resp(200, {"retCode": 0, "result": {"b": bids, "a": asks}})


M = lambda **k: dict(dict(api_base="https://api.bybit.test", market_symbol="BTCUSDT", market_type="spot", quote_symbol="USDT"), **k)


def test_bybit_fetch(net):
    net.on("/v5/market/orderbook", bybit_book([["100.5", "2"]], [["101.5", "3"]]))
    q = Bybit().fetch(M())
    assert q == dict(bid=100.5, ask=101.5, price=101.0, bid_depth=2.0, ask_depth=3.0)
    assert net.calls[0]["params"] == dict(category="spot", symbol="BTCUSDT", limit=1)
    Bybit().fetch(M(market_type="perp", market_symbol="BTCPERP")); assert net.calls[1]["params"]["category"] == "linear"
    net.routes.clear(); net.on("/v5/market/orderbook", bybit_book([], [["1", "1"]]))
    with pytest.raises(RuntimeError, match="empty order book"): Bybit().fetch(M())


def test_bybit_book_depth(net):
    net.on("/v5/market/orderbook", bybit_book([[str(100 - i), "1"] for i in range(50)], [[str(101 + i), "1"] for i in range(50)]))
    b = Bybit().book(M(), 5); assert b["kind"] == "orderbook" and len(b["bids"]) == 5 and b["bids"][0] == [100.0, 1.0] and net.calls[0]["params"]["limit"] == 5
    Bybit().book(M(), 500); assert net.calls[1]["params"]["limit"] == 200                                                 # the venue's own cap


@pytest.mark.parametrize("market_type,body,ok", [
    ("spot", {"retCode": 0, "result": {"list": [{"symbol": "X"}]}}, True), ("perp", {"retCode": 0, "result": {"list": [{"symbol": "X"}]}}, True),
    ("spot", {"retCode": 0, "result": {"list": []}}, False), ("spot", {"retCode": 10001, "retMsg": "bad"}, False), ("spot", {"retCode": 0}, False),
])
def test_bybit_validate(net, market_type, body, ok):
    net.on("/v5/market/tickers", Resp(200, body)); ex = NS(api_base="https://api.bybit.test")
    if ok: Bybit().validate(ex, market_type, "SYM", "USDT")
    else:
        with pytest.raises(ValueError, match="Bybit has no"): Bybit().validate(ex, market_type, "SYM", "USDT")
    assert net.calls[0]["params"]["category"] == ("spot" if market_type == "spot" else "linear")


def test_bybit_validate_rejects_other_market_types(net):
    with pytest.raises(ValueError, match="'spot' or 'perp'"): Bybit().validate(NS(api_base="x"), "dex", "S", "USDT")


def test_bybit_check_account(net):
    assert Bybit().check_account({}, False) == (False, "needs credentials named api_key and api_secret")
    assert Bybit().check_account({"api_key": "k"}, True)[0] is False
    net.on("/v5/account/wallet-balance", Resp(200, {"retCode": 0, "result": {"list": [{"totalEquity": "1234.5"}]}}))
    ok, detail = Bybit().check_account({"api_key": "KEY", "api_secret": "SECRET"}, True)
    assert ok and detail == "connected (demo), equity 1,234.50"
    c = net.calls[0]; assert c["url"].startswith("https://api-demo.bybit.com/") and c["headers"]["X-BAPI-API-KEY"] == "KEY"
    expect = hmac.new(b"SECRET", (c["headers"]["X-BAPI-TIMESTAMP"] + "KEY" + "5000" + "accountType=UNIFIED").encode(), hashlib.sha256).hexdigest()
    assert c["headers"]["X-BAPI-SIGN"] == expect                                                                         # the signature covers timestamp, key, window and query
    assert Bybit().check_account({"api_key": "KEY", "api_secret": "SECRET"}, False)[1].startswith("connected (live)") and net.calls[1]["url"].startswith("https://api.bybit.com/")
    net.routes.clear(); net.on("/v5/account/wallet-balance", Resp(200, {"retCode": 10003, "retMsg": "API key is invalid"}))
    assert Bybit().check_account({"api_key": "k", "api_secret": "s"}, False) == (False, "Bybit error 10003: API key is invalid")
    net.routes.clear(); net.on("/v5/account/wallet-balance", lambda u, p: (_ for _ in ()).throw(ConnectionError("no route")))
    assert Bybit().check_account({"api_key": "k", "api_secret": "s"}, False) == (False, "ConnectionError: no route")


# ---- binance
def test_binance_fetch(net):
    net.on("/api/v3/ticker/bookTicker", Resp(200, {"bidPrice": "100.0", "askPrice": "102.0", "bidQty": "1.5", "askQty": "2.5"}))
    assert Binance().fetch(M(api_base="https://api.binance.test")) == dict(bid=100.0, ask=102.0, price=101.0, bid_depth=1.5, ask_depth=2.5)
    assert net.calls[0]["params"] == {"symbol": "BTCUSDT"}
    with pytest.raises(ValueError, match="spot markets only"): Binance().fetch(M(market_type="perp"))


@pytest.mark.parametrize("depth,limit", [(1, 5), (5, 5), (7, 10), (20, 20), (21, 50), (51, 100), (200, 500)])
def test_binance_book_rounds_the_limit_up(net, depth, limit):
    net.on("/api/v3/depth", Resp(200, {"bids": [[str(100 - i), "1"] for i in range(500)], "asks": [[str(101 + i), "1"] for i in range(500)]}))
    b = Binance().book(M(), depth); assert net.calls[0]["params"]["limit"] == limit and len(b["bids"]) == depth and b["kind"] == "orderbook"


def test_binance_book_is_spot_only(net):
    with pytest.raises(ValueError, match="spot markets only"): Binance().book(M(market_type="perp"), 5)


def test_binance_validate(net):
    ex = NS(api_base="https://api.binance.test"); net.on("/api/v3/ticker/bookTicker", [Resp(200, {}), Resp(400), Resp(404), Resp(500)])
    Binance().validate(ex, "spot", "BTCUSDT", "USDT")
    for _ in range(2):
        with pytest.raises(ValueError, match="Binance has no spot symbol X"): Binance().validate(ex, "spot", "X", "USDT")
    with pytest.raises(requests.HTTPError): Binance().validate(ex, "spot", "X", "USDT")                                   # a server error is not "no such symbol"
    with pytest.raises(ValueError, match="spot' only"): Binance().validate(ex, "perp", "X", "USDT")
    assert net.calls[0]["timeout"] == 15


# ---- jupiter
MINT = "So11111111111111111111111111111111111111112"; USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JM = dict(api_base="https://jup.test", market_symbol=MINT, market_type="dex", quote_symbol="USDC")


def jupiter_net(net, sell_price=99.0, buy_price=101.0, routes=True, ref=100.0):
    """Token with 9 decimals, USDC with 6. A swap quote of `usd` dollars sells/buys at the given price per token."""
    net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {MINT: {"usdPrice": ref}}))
    def quote(url, p):
        if not routes: return Resp(400)
        amount = int(p["amount"])
        if p["inputMint"] == MINT:                        # selling the token: amount is token units, we get USDC
            tokens = amount / 1e9; return Resp(200, {"inAmount": str(amount), "outAmount": str(int(tokens * sell_price * 1e6))})
        usd = amount / 1e6; return Resp(200, {"inAmount": str(amount), "outAmount": str(int(usd / buy_price * 1e9))})
    net.on("/swap/v1/quote", quote)


def test_jupiter_fetch_derives_bid_and_ask_from_swap_quotes(net):
    jupiter_net(net); q = Jupiter().fetch(JM)
    assert q["bid"] == pytest.approx(99.0, rel=1e-6) and q["ask"] == pytest.approx(101.0, rel=1e-6) and q["price"] == pytest.approx(100.0, rel=1e-6) and "bid_depth" not in q
    quotes = [c for c in net.calls if "/swap/v1/quote" in c["url"]]
    assert quotes[0]["params"]["inputMint"] == MINT and quotes[0]["params"]["slippageBps"] == 50 and int(quotes[0]["params"]["amount"]) == 5 * 10 ** 9      # $500 at $100
    assert quotes[1]["params"]["inputMint"] == USDC and int(quotes[1]["params"]["amount"]) == 500 * 10 ** 6
    assert 0.2 not in net.sleeps                                                                                                              # no pause between the two quotes any more: the scheduler budget limits Jupiter


def test_jupiter_obeys_its_settings(net):
    jupiter_net(net); settings_service.update({"jupiter.quote_usd": 1000, "jupiter.slippage_bps": 25})
    Jupiter().fetch(JM); quotes = [c for c in net.calls if "/swap/v1/quote" in c["url"]]
    assert int(quotes[1]["params"]["amount"]) == 1000 * 10 ** 6 and quotes[0]["params"]["slippageBps"] == 25


def test_jupiter_without_a_route_is_an_error(net):
    jupiter_net(net, routes=False)
    with pytest.raises(RuntimeError, match="no swap route"): Jupiter().fetch(JM)
    with pytest.raises(RuntimeError, match="no swap route"): Jupiter().book(JM, 5)


def test_jupiter_retries_429_and_5xx_but_not_4xx(net):
    net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {MINT: {"usdPrice": 100}}))
    answers = {"n": 0}
    def flaky(url, p):
        answers["n"] += 1
        return [Resp(429), Resp(500), Resp(200, {"inAmount": "5000000000", "outAmount": "495000000"})][min(answers["n"], 3) - 1] if p["inputMint"] == MINT else Resp(200, {"inAmount": "500000000", "outAmount": "4950000000"})
    net.on("/swap/v1/quote", flaky); settings_service.update({"jupiter.retry_backoff_s": 3})
    q = Jupiter().fetch(JM); assert q["bid"] == pytest.approx(99.0) and answers["n"] >= 3 and [s for s in net.sleeps if s != 0.2] == [3.0, 6.0]       # 3 s x attempt number
    net.calls.clear(); net.sleeps.clear(); net.routes.clear()
    net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {MINT: {"usdPrice": 100}})); net.on("/swap/v1/quote", Resp(404))
    with pytest.raises(RuntimeError): Jupiter().fetch(JM)
    assert len([c for c in net.calls if "/swap/v1/quote" in c["url"]]) == 2 and [s for s in net.sleeps if s != 0.2] == []                      # 404: no retry, "no route"


def test_jupiter_attempt_limit_follows_the_setting(net):
    net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {MINT: {"usdPrice": 100}})); net.on("/swap/v1/quote", Resp(429))
    settings_service.update({"jupiter.max_attempts": 2})
    with pytest.raises(RuntimeError): Jupiter().fetch(JM)
    assert len([c for c in net.calls if "/swap/v1/quote" in c["url"]]) == 4                                                                   # 2 attempts for each of the two quotes


def test_jupiter_book_ladder(net):
    jupiter_net(net); settings_service.update({"jupiter.ladder_usd": "100, 1000", "jupiter.ladder_pause_s": 0.4})
    b = Jupiter().book(JM, 5); assert b["kind"] == "quotes" and [l["usd"] for l in b["levels"]] == [100, 1000]
    l = b["levels"][0]; assert l["sell_px"] == pytest.approx(99.0, rel=1e-6) and l["buy_px"] == pytest.approx(101.0, rel=1e-6) and l["sell_qty"] == pytest.approx(1.0) and l["buy_qty"] == pytest.approx(100 / 101, rel=1e-4)
    assert net.sleeps.count(0.4) == 4                                                                                                         # a pause after every quote


def test_jupiter_ladder_stops_at_the_first_size_without_a_route(net):
    net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {MINT: {"usdPrice": 100}}))
    def quote(url, p):
        usd = int(p["amount"]) / 1e6 if p["inputMint"] == USDC else int(p["amount"]) / 1e9 * 100
        return Resp(400) if usd > 600 else Resp(200, {"inAmount": p["amount"], "outAmount": "1000000" if p["inputMint"] == MINT else "10000000"})
    net.on("/swap/v1/quote", quote); settings_service.update({"jupiter.ladder_usd": "100,500,1000,5000"})
    assert [l["usd"] for l in Jupiter().book(JM, 5)["levels"]] == [100, 500]


def test_jupiter_validate(net):
    ex = NS(api_base="https://jup.test"); jupiter_net(net)
    Jupiter().validate(ex, "dex", MINT, "USDC")
    q = [c for c in net.calls if "/swap/v1/quote" in c["url"]][-1]; assert int(q["params"]["amount"]) == 100 * 10 ** 6                      # $100 probe
    with pytest.raises(ValueError, match="only has dex markets"): Jupiter().validate(ex, "spot", MINT, "USDC")
    with pytest.raises(ValueError, match="must be quoted in"): Jupiter().validate(ex, "dex", MINT, "EUR")
    net.routes.clear(); net.on("/tokens/v2/search", Resp(200, [])); 
    with pytest.raises(ValueError, match="does not know that token"): Jupiter().validate(NS(api_base="https://jup.test"), "dex", "Unknown", "USDC")


def test_jupiter_validate_price_and_route_checks(net):
    ex = NS(api_base="https://jup.test"); net.on("/tokens/v2/search", Resp(200, [{"id": MINT, "decimals": 9}])); net.on("/price/v3", Resp(200, {}))
    with pytest.raises(ValueError, match="no price"): Jupiter().validate(ex, "dex", MINT, "USDC")
    net.routes.clear(); jupiter_net(net, routes=False); j = Jupiter(); j._decimals[MINT] = 9
    with pytest.raises(ValueError, match="no swap route"): j.validate(ex, "dex", MINT, "USDC")


def test_jupiter_quote_assets_are_a_setting(net):
    ex = NS(api_base="https://jup.test"); jupiter_net(net); settings_service.update({"jupiter.quote_assets": f"DAI={USDC}:6"})
    Jupiter().validate(ex, "dex", MINT, "DAI")                                                           # a new quote asset is accepted ...
    with pytest.raises(ValueError, match="must be quoted in"): Jupiter().validate(ex, "dex", MINT, "USDC")   # ... and the old ones are not
    with pytest.raises(ValueError, match="only support"): Jupiter().fetch(dict(JM, quote_symbol="USDC"))
    assert Jupiter().fetch(dict(JM, quote_symbol="DAI"))["bid"] == pytest.approx(99.0, rel=1e-6)


def test_jupiter_caches_token_decimals(net):
    jupiter_net(net); j = Jupiter(); j.fetch(JM); j.fetch(JM)
    assert len([c for c in net.calls if "/tokens/v2/search" in c["url"]]) == 1


def test_every_registered_adapter_implements_the_interface():
    from backend.engine import exchanges
    assert set(exchanges.ADAPTERS) == {"jupiter", "bybit", "binance"}
    for name, a in exchanges.ADAPTERS.items():
        assert a.name == name and callable(a.fetch) and callable(a.book) and callable(a.validate) and callable(a.check_account)
    assert exchanges.get("nope") is None


# ---- batch quotes (fetch_many): one request per venue group
BM = lambda i, sym, base="https://api.bybit.test", typ="spot": {"id": i, "api_base": base, "market_type": typ, "market_symbol": sym}


def test_bybit_fetch_many_uses_one_tickers_call_per_category(net):
    net.on("/v5/market/tickers", lambda url, p: Resp(200, {"result": {"list": [
        {"symbol": "BTCUSDT", "bid1Price": "100", "bid1Size": "2", "ask1Price": "102", "ask1Size": "3"},
        {"symbol": "ETHUSDT", "bid1Price": "", "bid1Size": "", "ask1Price": "", "ask1Size": ""}]}} if p["category"] == "spot" else {"result": {"list": []}}))
    out = Bybit().fetch_many([BM(1, "BTCUSDT"), BM(2, "ETHUSDT"), BM(3, "XRPUSDT"), BM(4, "BTCPERP", typ="perp"), BM(5, "ETHPERP", typ="perp")])
    assert [c["params"]["category"] for c in net.calls] == ["spot", "linear"]                                   # 5 markets, 2 requests
    assert out[1] == dict(bid=100.0, ask=102.0, price=101.0, bid_depth=2.0, ask_depth=3.0)
    assert isinstance(out[2], RuntimeError) and "empty order book" in str(out[2]) and "not in tickers" in str(out[3])
    assert "not in tickers" in str(out[4])


def test_bybit_fetch_many_single_market_and_failure(net):
    net.on("/v5/market/orderbook", Resp(200, {"result": {"b": [["10", "1"]], "a": [["11", "2"]]}}))
    out = Bybit().fetch_many([BM(1, "BTCUSDT")]); assert out[1]["bid"] == 10.0 and net.calls[0]["url"].endswith("/orderbook")     # a group of one = the plain fetch
    net.calls.clear(); net.routes.clear(); net.on("/v5/market/tickers", Resp(500))
    out = Bybit().fetch_many([BM(1, "BTCUSDT"), BM(2, "ETHUSDT")]); assert all(isinstance(v, requests.HTTPError) for v in out.values()) and len(net.calls) == 1   # one failed call, every market gets the error


def test_binance_fetch_many_sends_the_symbol_list_once(net):
    net.on("/api/v3/ticker/bookTicker", lambda url, p: Resp(200, [{"symbol": "BTCUSDT", "bidPrice": "100", "bidQty": "1", "askPrice": "101", "askQty": "2"}]))
    out = Binance().fetch_many([BM(1, "BTCUSDT", "https://api.binance.test"), BM(2, "ETHUSDT", "https://api.binance.test"), BM(3, "BTCPERP", "https://api.binance.test", "perp")])
    assert len(net.calls) == 1 and net.calls[0]["params"]["symbols"] == '["BTCUSDT","ETHUSDT"]'
    assert out[1]["ask"] == 101.0 and "not in bookTicker" in str(out[2]) and "spot markets only" in str(out[3])


def test_binance_fetch_many_falls_back_per_market_on_http_400(net):
    class Bad(Resp):
        def raise_for_status(self): raise requests.HTTPError("400", response=self)
    def answer(url, p):
        if "symbols" in p: return Bad(400)
        return Resp(200, {"bidPrice": "1", "bidQty": "1", "askPrice": "2", "askQty": "1"})
    net.on("/api/v3/ticker/bookTicker", answer)
    out = Binance().fetch_many([BM(1, "BTCUSDT", "https://api.binance.test"), BM(2, "NOPE", "https://api.binance.test")])
    assert len(net.calls) == 3 and out[1]["bid"] == 1.0 and out[2]["ask"] == 2.0                  # the list call, then one call per market


def test_default_fetch_many_returns_exceptions_instead_of_raising(fakes):
    f = fakes["jupiter"]; f.quotes["A"] = dict(bid=1.0, ask=2.0, price=1.5); f.quotes["B"] = ValueError("bad")
    out = f.fetch_many([BM(1, "A"), BM(2, "B")]); assert out[1]["bid"] == 1.0 and isinstance(out[2], ValueError)
    assert Jupiter.calls_per_fetch == 3 and Bybit.calls_per_fetch == 1 and Bybit.batch and Binance.batch and not Jupiter.batch
