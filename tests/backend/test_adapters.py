"""Exchange adapters against mocked HTTP: parsing, validation, retries, and the settings they obey. Nothing here touches the network."""
import hashlib, hmac

import requests                     # the test seam: the `net` fixture replaces requests.get and requests.post, which BARestEngine is the only caller of
from types import SimpleNamespace as NS

import pytest

from backend.engine.exchange.common import BARestEngine as Rest
from backend.engine.exchange.common.BARestEngine import HTTPError
from backend.engine.exchange.cex.binance import BABinance as Binance
from backend.engine.exchange.cex.bybit import BABybit as Bybit
from backend.engine.exchange.cex.lbank import BALbank as Lbank
from backend.engine.exchange.cex.mexc import BAMexc as Mexc
from backend.engine.exchange.dex.jupiter import BAJupiter as Jupiter
from backend.service import BASettingsService as settings_service


class Resp:
    def __init__(self, status=200, body=None, headers=None): self.status_code, self._body, self.headers = status, body if body is not None else {}, headers or {}
    def json(self): return self._body
    def raise_for_status(self):
        if self.status_code >= 400: raise HTTPError(f"{self.status_code} error")


class Net:
    """Replaces requests.get and requests.post. `routes`: list of (url-substring, handler | Resp | list of Resp). Records every call."""
    def __init__(self): self.routes, self.calls, self.sleeps = [], [], []
    def on(self, part, answer): self.routes.append([part, answer]); return self
    def __call__(self, url, params=None, timeout=None, headers=None, json=None, **kw):
        self.calls.append(dict(url=url, params=dict(params or {}), timeout=timeout, headers=headers, body=json))
        for r in self.routes:
            if r[0] in url:
                a = r[1]
                if isinstance(a, list): a = a.pop(0) if len(a) > 1 else a[0]
                return a(url, params or {}) if callable(a) else a
        raise AssertionError(f"unexpected request {url}")


@pytest.fixture
def net(monkeypatch):
    n = Net(); monkeypatch.setattr(requests, "get", n); monkeypatch.setattr(requests, "post", n); monkeypatch.setattr("time.sleep", lambda s: n.sleeps.append(s)); return n


# ---- BARestEngine.get_json
def test_get_json_returns_the_body_and_uses_the_timeout_setting(net):
    net.on("/x", Resp(200, {"a": 1})); settings_service.update({"http.timeout_s": 7})
    assert Rest.get_json("https://h/x", q=1) == {"a": 1} and net.calls[0]["timeout"] == 7 and net.calls[0]["params"] == {"q": 1}


def test_get_json_retries_429_with_growing_backoff(net):
    net.on("/x", [Resp(429), Resp(429), Resp(200, {"ok": True})])
    assert Rest.get_json("https://h/x") == {"ok": True} and net.sleeps == [2.0, 4.0] and len(net.calls) == 3          # step 2 s x attempt number
    net.calls.clear(); net.sleeps.clear(); net.routes.clear(); net.on("/x", Resp(429))
    settings_service.update({"http.max_attempts": 2, "http.backoff_s": 0.5})
    with pytest.raises(HTTPError): Rest.get_json("https://h/x")
    assert len(net.calls) == 2 and net.sleeps == [0.5, 1.0]                                                              # the settings are obeyed


def test_get_json_does_not_retry_other_errors(net):
    net.on("/x", Resp(500))
    with pytest.raises(HTTPError): Rest.get_json("https://h/x")
    assert len(net.calls) == 1 and net.sleeps == []


def test_get_json_sends_the_headers(net):
    net.on("/x", Resp(200, {"a": 1}))
    assert Rest.get_json("https://h/x", headers={"ex-timestamp": "1"}, q=1) == {"a": 1}
    assert net.calls[0]["headers"] == {"ex-timestamp": "1"} and net.calls[0]["params"] == {"q": 1}


# ---- BARestEngine.post_json
def test_post_json_posts_the_body_and_uses_the_timeout_setting(net):
    net.on("/y", Resp(200, {"ok": True})); settings_service.update({"http.timeout_s": 7})
    assert Rest.post_json("https://h/y", body={"category": "spot"}) == {"ok": True}
    assert net.calls[0]["body"] == {"category": "spot"} and net.calls[0]["timeout"] == 7


def test_post_json_retries_429_with_growing_backoff(net):
    net.on("/y", [Resp(429), Resp(429), Resp(200, {"ok": True})])
    assert Rest.post_json("https://h/y", body={}) == {"ok": True} and net.sleeps == [2.0, 4.0] and len(net.calls) == 3


def test_post_json_does_not_retry_other_errors(net):
    net.on("/y", Resp(500))
    with pytest.raises(HTTPError): Rest.post_json("https://h/y")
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
    with pytest.raises(HTTPError): Binance().validate(ex, "spot", "X", "USDT")                                   # a server error is not "no such symbol"
    with pytest.raises(ValueError, match="spot' only"): Binance().validate(ex, "perp", "X", "USDT")
    assert net.calls[0]["timeout"] == 15


# ---- jupiter (ONE quote endpoint: {api_base}/swap/v2/order; token prices come from the replies' own USD values)
MINT = "So11111111111111111111111111111111111111112"; USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JM = dict(api_base="https://jup.test", market_symbol=None, market_type="dex", quote_symbol="USDC", base_address=MINT, base_decimals=9, quote_address=USDC, quote_decimals=6)
TOK_B, TOK_Q = NS(address=MINT, decimals=9, symbol="SOL"), NS(address=USDC, decimals=6, symbol="USDC")


def jupiter_net(net, bpx=100.0, qpx=1.0, sell=99.0, buy=101.0, routes=True):
    """Base token with 9 decimals at `bpx` USD, quote token with 6 at `qpx` USD. Selling base gets `sell` quote tokens per base token, buying pays `buy`."""
    def order(url, p):
        if not routes: return Resp(400)
        amt = int(p["amount"])
        if p["inputMint"] == MINT:                                        # sell base for quote
            base = amt / 1e9; out = base * sell
            return Resp(200, dict(inAmount=str(amt), outAmount=str(int(out * 1e6)), inUsdValue=base * bpx, outUsdValue=out * qpx, priceImpactPct="-0.001", feeBps=10, router="jupiterz", swapType="rfq", gasless=True, requestId="r1"))
        quote = amt / 1e6; out = quote / buy                              # buy base with quote
        return Resp(200, dict(inAmount=str(amt), outAmount=str(int(out * 1e9)), inUsdValue=quote * qpx, outUsdValue=out * bpx, priceImpactPct="-0.002", router="metis", swapType="onchain"))
    net.on("/swap/v2/order", order)
    net.on("/tokens/v2/search", lambda url, p: Resp(200, [{"id": p["query"], "symbol": "SOL", "decimals": 9}] if p["query"] == MINT else []))


def orders(net): return [c for c in net.calls if "/swap/v2/order" in c["url"]]


def test_jupiter_fetch_derives_bid_and_ask_from_swap_quotes(net):
    jupiter_net(net); j = Jupiter(); q = j.fetch(JM)
    assert q["bid"] == pytest.approx(99.0, rel=1e-6) and q["ask"] == pytest.approx(101.0, rel=1e-6) and q["price"] == pytest.approx(100.0, rel=1e-6) and "bid_depth" not in q
    o = orders(net); assert all(c["url"] == "https://jup.test/swap/v2/order" for c in o) and all("slippageBps" not in c["params"] for c in o)          # ONE endpoint, no /price/v3
    assert len(o) == 3 and not [c for c in net.calls if "/price" in c["url"]]
    assert o[0]["params"] == dict(inputMint=MINT, outputMint=USDC, amount=10 ** 7)                       # first use: a probe of 0.01 token that only reads the USD values
    assert o[1]["params"]["inputMint"] == MINT and int(o[1]["params"]["amount"]) == 5 * 10 ** 9           # $500 at $100
    assert o[2]["params"]["inputMint"] == USDC and int(o[2]["params"]["amount"]) == 500 * 10 ** 6
    assert q["route"] == "jupiterz rfq / metis onchain" and q["impact_bps"] == 20.0                          # what the quotes say about themselves: both routes, the worse impact
    net.calls.clear(); j.fetch(JM); assert len(orders(net)) == 2                                          # prices are known now: two requests per market (calls_per_fetch)


def test_jupiter_sizes_by_each_tokens_own_usd_price_not_by_a_dollar_quote(net):
    jupiter_net(net, bpx=3000.0, qpx=100000.0, sell=0.0299, buy=0.0301)           # a WBTC-like quote token worth $100k
    jm = dict(JM, quote_decimals=6); q = Jupiter().fetch(jm)
    assert q["bid"] == pytest.approx(0.0299, rel=1e-4) and q["ask"] == pytest.approx(0.0301, rel=1e-4)
    o = orders(net); assert int(o[1]["params"]["amount"]) == round(500 / 3000 * 1e9) and int(o[2]["params"]["amount"]) == round(500 / 100000 * 1e6)    # $500 of each token


def test_jupiter_obeys_its_settings(net):
    jupiter_net(net); settings_service.update({"dex.jupiter.quote_usd": 1000})
    Jupiter().fetch(JM); assert int(orders(net)[2]["params"]["amount"]) == 1000 * 10 ** 6


def test_jupiter_without_a_route_is_an_error(net):
    jupiter_net(net, routes=False)
    with pytest.raises(RuntimeError, match="no swap route"): Jupiter().fetch(JM)


def test_jupiter_market_without_tokens_is_refused(net):
    with pytest.raises(ValueError, match="no tokens"): Jupiter().fetch(dict(JM, base_address=None))


def test_jupiter_swap_quote_fields(net):
    jupiter_net(net); q = Jupiter().quote_swap("https://jup.test", MINT, USDC, 10 ** 9)
    assert (q.amount_in, q.amount_out, q.router, q.swap_type, q.fee_bps, q.gasless, q.request_id) == (10 ** 9, 99 * 10 ** 6, "jupiterz", "rfq", 10, True, "r1")
    assert q.in_usd == pytest.approx(100.0) and q.out_usd == pytest.approx(99.0) and q.price_impact_bps == pytest.approx(-10.0)          # priceImpactPct is a fraction
    net.routes.clear(); net.on("/swap/v2/order", Resp(200, dict(inAmount="5", outAmount="0")))
    assert Jupiter().quote_swap("https://jup.test", MINT, USDC, 5) is None                                                               # no output amount = no route


def test_jupiter_429_waits_until_the_rate_limit_reset_and_5xx_uses_the_step_backoff(net, monkeypatch):
    import time
    jupiter_net(net); monkeypatch.setattr(time, "time", lambda: 1000.0); answers = {"n": 0}
    good = net.routes[0][1]
    def flaky(url, p):
        answers["n"] += 1
        if answers["n"] == 1: return Resp(429, headers={"x-ratelimit-reset": "1007"})
        if answers["n"] == 2: return Resp(429)                                                  # no header: step backoff of attempt 2
        if answers["n"] == 3: return Resp(500)
        return good(url, p)
    net.routes[0][1] = flaky; settings_service.update({"dex.jupiter.retry_backoff_s": 3, "dex.jupiter.max_attempts": 5})
    assert Jupiter().quote_swap("https://jup.test", MINT, USDC, 10 ** 9).amount_out == 99 * 10 ** 6
    assert net.sleeps == [7.0, 6.0, 9.0]                                                         # reset - now; 3 s x 2; 3 s x 3


def test_jupiter_wait_is_capped_by_the_http_timeout(net, monkeypatch):
    import time
    monkeypatch.setattr(time, "time", lambda: 1000.0); net.on("/swap/v2/order", Resp(429, headers={"x-ratelimit-reset": "999999"}))
    settings_service.update({"dex.jupiter.max_attempts": 2})
    assert Jupiter().quote_swap("https://jup.test", MINT, USDC, 1) is None and net.sleeps == [15.0, 15.0]


def test_jupiter_4xx_is_no_route_without_a_retry(net):
    net.on("/swap/v2/order", Resp(404))
    assert Jupiter().quote_swap("https://jup.test", MINT, USDC, 1) is None and len(orders(net)) == 1 and net.sleeps == []


def test_jupiter_attempt_limit_follows_the_setting(net):
    net.on("/swap/v2/order", Resp(429)); settings_service.update({"dex.jupiter.max_attempts": 2})
    assert Jupiter().quote_swap("https://jup.test", MINT, USDC, 1) is None and len(orders(net)) == 2


def test_a_dex_has_no_live_book_of_its_own(net):
    with pytest.raises(ValueError, match="DEX: it has no live order book"): Jupiter().book(JM, 5)                       # the live view reads the stored quote (service/books.py)


def test_capabilities_and_dex_settings_of_every_adapter():
    from backend.engine import exchange
    from backend.engine.exchange.common import BADexExchange as DexExchange
    from backend.entity import BY_KEY
    assert Jupiter().capabilities == ["swap_quote"] and Bybit().capabilities == ["bulk_book"] and Binance().capabilities == ["bulk_book"]
    for name, a in exchange.ADAPTERS.items():
        if isinstance(a, DexExchange):
            for key in ("quote_usd", "validate_usd", "max_attempts", "retry_backoff_s"): assert f"dex.{name}.{key}" in BY_KEY, (name, key)      # a DEX adapter ships its dex.<name>.* settings
            assert f"sched.{name}.rps" in BY_KEY and "swap_quote" in a.capabilities
            assert (f"dex.{name}.price_max_age_s" in BY_KEY) == (not a.quote_has_usd)                                        # an adapter whose quotes carry no USD values has a price refresh setting


def test_jupiter_validate(net):
    ex = NS(api_base="https://jup.test"); jupiter_net(net)
    Jupiter().validate(ex, "dex", None, "USDC", (TOK_B, TOK_Q))
    assert int(orders(net)[-1]["params"]["amount"]) == 100 * 10 ** 6 and orders(net)[-1]["params"]["inputMint"] == USDC                   # $100 probe, buying the base
    with pytest.raises(ValueError, match="only has dex markets"): Jupiter().validate(ex, "spot", "X", "USDC")
    with pytest.raises(ValueError, match="needs its base and quote token"): Jupiter().validate(ex, "dex", None, "USDC")


def test_jupiter_validate_route_checks(net):
    ex = NS(api_base="https://jup.test"); jupiter_net(net, routes=False)
    with pytest.raises(ValueError, match="cannot quote them"): Jupiter().validate(ex, "dex", None, "USDC", (TOK_B, TOK_Q))
    net.routes.clear(); jupiter_net(net); good = net.routes[0][1]
    net.routes[0][1] = lambda url, p: good(url, p) if p["inputMint"] == MINT else Resp(400)                                              # sells fine, buying at the validation size has no route
    with pytest.raises(ValueError, match="no swap route"): Jupiter().validate(ex, "dex", None, "USDC", (TOK_B, TOK_Q))


def test_jupiter_describe_token(net):
    jupiter_net(net); assert Jupiter().describe_token("https://jup.test", MINT) == ("SOL", 9)
    with pytest.raises(ValueError, match="does not know that token"): Jupiter().describe_token("https://jup.test", "Unknown")


def test_every_registered_adapter_implements_the_interface():
    from backend.engine import exchange
    assert set(exchange.ADAPTERS) == {"jupiter", "bybit", "binance", "mexc", "lbank"}
    for name, a in exchange.ADAPTERS.items():
        assert a.name == name and callable(a.fetch) and callable(a.book) and callable(a.validate) and callable(a.check_account)
    assert exchange.get("nope") is None



# ---- batch quotes (fetch_many): one request per venue group
BM = lambda i, sym, base="https://api.bybit.test", typ="spot": {"id": i, "api_base": base, "market_type": typ, "market_symbol": sym}


def test_bybit_fetch_many_uses_one_tickers_call_per_category(net):
    net.on("/v5/market/tickers", lambda url, p: Resp(200, {"result": {"list": [
        {"symbol": "BTCUSDT", "bid1Price": "100", "bid1Size": "2", "ask1Price": "102", "ask1Size": "3"},
        {"symbol": "ETHUSDT", "bid1Price": "", "bid1Size": "", "ask1Price": "", "ask1Size": ""}]}} if p["category"] == "spot" else {"result": {"list": []}}))
    out = Bybit().fetch_many([BM(1, "BTCUSDT"), BM(2, "ETHUSDT"), BM(3, "XRPUSDT"), BM(4, "BTCPERP", typ="perp"), BM(5, "ETHPERP", typ="perp")])
    assert [c["params"]["category"] for c in net.calls] == ["spot", "linear"]                                   # 5 markets, 2 requests
    assert out[1] == dict(bid=100.0, ask=102.0, price=101.0, bid_depth=2.0, ask_depth=3.0)
    assert isinstance(out[2], RuntimeError) and "empty order book" in str(out[2]) and "bybit sends no quote for XRPUSDT" in str(out[3])
    assert "bybit sends no quote for BTCPERP" in str(out[4])


def test_bybit_fetch_many_single_market_and_failure(net):
    net.on("/v5/market/orderbook", Resp(200, {"result": {"b": [["10", "1"]], "a": [["11", "2"]]}}))
    out = Bybit().fetch_many([BM(1, "BTCUSDT")]); assert out[1]["bid"] == 10.0 and net.calls[0]["url"].endswith("/orderbook")     # a group of one = the plain fetch
    net.calls.clear(); net.routes.clear(); net.on("/v5/market/tickers", Resp(500))
    out = Bybit().fetch_many([BM(1, "BTCUSDT"), BM(2, "ETHUSDT")]); assert all(isinstance(v, HTTPError) for v in out.values()) and len(net.calls) == 1   # one failed call, every market gets the error


def test_binance_fetch_many_sends_the_symbol_list_once(net):
    net.on("/api/v3/ticker/bookTicker", lambda url, p: Resp(200, [{"symbol": "BTCUSDT", "bidPrice": "100", "bidQty": "1", "askPrice": "101", "askQty": "2"}]))
    out = Binance().fetch_many([BM(1, "BTCUSDT", "https://api.binance.test"), BM(2, "ETHUSDT", "https://api.binance.test"), BM(3, "BTCPERP", "https://api.binance.test", "perp")])
    assert len(net.calls) == 1 and net.calls[0]["params"]["symbols"] == '["BTCUSDT","ETHUSDT"]'
    assert out[1]["ask"] == 101.0 and "binance sends no quote for ETHUSDT" in str(out[2]) and "spot markets only" in str(out[3])


def test_binance_fetch_many_falls_back_per_market_on_http_400(net):
    class Bad(Resp):
        def raise_for_status(self): raise HTTPError("400", response=self)
    def answer(url, p):
        if "symbols" in p: return Bad(400)
        return Resp(200, {"bidPrice": "1", "bidQty": "1", "askPrice": "2", "askQty": "1"})
    net.on("/api/v3/ticker/bookTicker", answer)
    out = Binance().fetch_many([BM(1, "BTCUSDT", "https://api.binance.test"), BM(2, "NOPE", "https://api.binance.test")])
    assert len(net.calls) == 3 and out[1]["bid"] == 1.0 and out[2]["ask"] == 2.0                  # the list call, then one call per market


# ---- mexc
def test_mexc_fetch(net):
    net.on("/api/v3/ticker/bookTicker", Resp(200, {"symbol": "BTCUSDT", "bidPrice": "100.0", "askPrice": "102.0", "bidQty": "1.5", "askQty": "2.5"}))
    assert Mexc().fetch(M(api_base="https://api.mexc.test")) == dict(bid=100.0, ask=102.0, price=101.0, bid_depth=1.5, ask_depth=2.5)
    assert net.calls[0]["params"] == {"symbol": "BTCUSDT"}
    with pytest.raises(ValueError, match="spot markets only"): Mexc().fetch(M(market_type="perp"))


def test_mexc_book_depth(net):
    net.on("/api/v3/depth", Resp(200, {"bids": [["100", "1"], ["99", "2"]], "asks": [["101", "1"]]}))
    b = Mexc().book(M(api_base="https://api.mexc.test"), 5)
    assert net.calls[0]["params"]["limit"] == 5 and b["kind"] == "orderbook" and b["bids"][0] == [100.0, 1.0]
    Mexc().book(M(api_base="https://api.mexc.test"), 9000)
    assert net.calls[1]["params"]["limit"] == 5000                                                # the venue's own cap


def test_mexc_validate(net):
    ex = NS(api_base="https://api.mexc.test")
    net.on("/api/v3/exchangeInfo", [Resp(200, {"symbols": [{"symbol": "BTCUSDT"}]}), Resp(200, {"symbols": []}), Resp(200, {})])
    Mexc().validate(ex, "spot", "BTCUSDT", "USDT")
    for _ in range(2):
        with pytest.raises(ValueError, match="MEXC has no spot symbol X"): Mexc().validate(ex, "spot", "X", "USDT")
    with pytest.raises(ValueError, match="spot' only"): Mexc().validate(ex, "perp", "X", "USDT")
    assert net.calls[0]["params"] == {"symbol": "BTCUSDT"}


def test_mexc_check_account(net):
    assert Mexc().check_account({}, False) == (False, "needs credentials named api_key and api_secret")
    net.on("/api/v3/account", Resp(200, {"balances": [{"asset": "USDT", "free": "1234.5", "locked": "0"}]}))
    ok, detail = Mexc().check_account({"api_key": "KEY", "api_secret": "SECRET"}, True)
    assert ok and detail == "connected (live), USDT balance 1,234.50"                             # MEXC has no demo host
    c = net.calls[0]
    assert c["url"].startswith("https://api.mexc.com/api/v3/account?") and c["headers"]["X-MEXC-APIKEY"] == "KEY"
    qs = c["url"].split("/api/v3/account?", 1)[1].split("&signature=")[0]
    assert qs.split("&")[1] == "recvWindow=5000" and qs.split("&")[0].startswith("timestamp=")
    assert c["url"].endswith("&signature=" + hmac.new(b"SECRET", qs.encode(), hashlib.sha256).hexdigest())
    net.routes.clear(); net.on("/api/v3/account", Resp(200, {"code": -2015, "msg": "Invalid API-key"}))
    assert Mexc().check_account({"api_key": "KEY", "api_secret": "SECRET"}, False) == (False, "MEXC error -2015: Invalid API-key")
    net.routes.clear(); net.on("/api/v3/account", lambda u, p: (_ for _ in ()).throw(ConnectionError("no route")))
    assert Mexc().check_account({"api_key": "KEY", "api_secret": "SECRET"}, False) == (False, "ConnectionError: no route")


def test_mexc_fetch_many_uses_one_all_symbols_call(net):
    net.on("/api/v3/ticker/bookTicker", Resp(200, [
        {"symbol": "BTCUSDT", "bidPrice": "100", "askPrice": "101", "bidQty": "1", "askQty": "2"},
        {"symbol": "ETHUSDT", "bidPrice": "10", "askPrice": "11", "bidQty": "1", "askQty": "2"},
        {"symbol": "EMPTYUSDT", "bidPrice": "", "askPrice": "1", "bidQty": "1", "askQty": "1"}]))
    out = Mexc().fetch_many([BM(1, "BTCUSDT", "https://api.mexc.test"), BM(2, "ETHUSDT", "https://api.mexc.test"), BM(3, "XRPUSDT", "https://api.mexc.test"),
                             BM(4, "EMPTYUSDT", "https://api.mexc.test"), BM(5, "BTCPERP", "https://api.mexc.test", "perp")])
    assert len(net.calls) == 1 and net.calls[0]["params"] == {}                                    # no symbol, no symbols list
    assert out[1]["ask"] == 101.0
    assert "mexc sends no quote for XRPUSDT" in str(out[3]) and "empty order book" in str(out[4]) and "spot markets only" in str(out[5])


def test_mexc_fetch_many_group_of_one_uses_the_symbol_call(net):
    net.on("/api/v3/ticker/bookTicker", Resp(200, {"symbol": "BTCUSDT", "bidPrice": "100", "askPrice": "101", "bidQty": "1", "askQty": "2"}))
    out = Mexc().fetch_many([BM(1, "BTCUSDT", "https://api.mexc.test")])
    assert out[1]["bid"] == 100.0 and net.calls[0]["params"] == {"symbol": "BTCUSDT"} and len(net.calls) == 1


# ---- lbank
def test_lbank_fetch(net):
    def rows(url, p):
        return Resp(200, {"code": 200, "message": "success", "data": {"list": [
            {"symbol": "btc_usdt", "bid1Price": "100.0", "bid1Size": "1.5", "ask1Price": "102.0", "ask1Size": "2.5"},
            {"symbol": "empty_usdt", "bid1Price": "", "bid1Size": "", "ask1Price": "", "ask1Size": ""}]}})
    net.on("/api/v3/market/tickers", rows)
    assert Lbank().fetch(M(api_base="https://api.lbank.test", market_symbol="btc_usdt")) == dict(bid=100.0, ask=102.0, price=101.0, bid_depth=1.5, ask_depth=2.5)
    c = net.calls[0]
    assert c["url"] == "https://api.lbank.test/api/v3/market/tickers" and c["body"] == {"category": "spot", "symbols": ["btc_usdt"]}
    assert c["headers"]["ex-timestamp"].isdigit() and len(c["headers"]["ex-timestamp"]) == 19                              # Unix nanoseconds
    with pytest.raises(RuntimeError, match="empty order book"): Lbank().fetch(M(api_base="https://api.lbank.test", market_symbol="empty_usdt"))
    with pytest.raises(ValueError, match="spot markets only"): Lbank().fetch(M(market_type="perp"))


def test_lbank_book_depth(net):
    net.on("/api/v3/market/depth", Resp(200, {"code": 200, "data": {"symbol": "btc_usdt",
        "bids": [{"price": "100", "quantity": "1"}, {"price": "99", "quantity": "2"}], "asks": [{"price": "101", "quantity": "1"}]}}))
    b = Lbank().book(M(api_base="https://api.lbank.test", market_symbol="btc_usdt"), 5)
    assert net.calls[0]["body"] == {"category": "spot", "symbol": "btc_usdt", "depth": 5}
    assert b["kind"] == "orderbook" and b["bids"] == [[100.0, 1.0], [99.0, 2.0]]
    Lbank().book(M(api_base="https://api.lbank.test", market_symbol="btc_usdt"), 500)
    assert net.calls[1]["body"]["depth"] == 200                                                   # the venue's own cap


def test_lbank_validate(net):
    ex = NS(api_base="https://api.lbank.test")
    net.on("/api/v3/market/symbols", [Resp(200, {"code": 200, "data": {"list": [{"symbol": "btc_usdt"}]}}),
                                      Resp(200, {"code": 200, "data": {"list": []}}),
                                      Resp(200, {"code": 1710012, "message": "Too many requests"})])
    Lbank().validate(ex, "spot", "btc_usdt", "USDT")
    with pytest.raises(ValueError, match="LBank has no spot symbol X"): Lbank().validate(ex, "spot", "X", "USDT")
    with pytest.raises(RuntimeError, match="error 1710012: Too many requests"): Lbank().validate(ex, "spot", "X", "USDT")
    with pytest.raises(ValueError, match="spot' only"): Lbank().validate(ex, "perp", "X", "USDT")


def test_lbank_check_account(net):
    assert Lbank().check_account({}, False) == (False, "needs credentials named api_key and api_secret")
    net.on("/api/v3/account/wallet-balance", Resp(200, {"code": 200, "message": "success",
        "data": {"currencyWalletList": [{"currency": "USDT", "equity": "1000", "walletBalance": "900"}]}}))
    ok, detail = Lbank().check_account({"api_key": "KEY", "api_secret": "SECRET"}, True)
    assert ok and detail == "connected (live), USDT balance 1,000.00"                             # LBank documents no demo host
    c = net.calls[0]; h = c["headers"]
    assert c["url"] == "https://openapi.lbank.com/api/v3/account/wallet-balance?category=spot"
    assert h["ex-api-key"] == "KEY" and h["ex-timestamp"].isdigit() and len(h["ex-timestamp"]) == 19 and len(h["ex-nonce"]) == 32
    payload = "\n".join(["GET", "/api/v3/account/wallet-balance", "category=spot", "", h["ex-timestamp"], h["ex-nonce"]])
    assert h["ex-signature"] == hmac.new(b"SECRET", payload.encode(), hashlib.sha256).hexdigest()
    net.routes.clear(); net.on("/api/v3/account/wallet-balance", Resp(200, {"code": 1710003, "message": "Invalid api key"}))
    assert Lbank().check_account({"api_key": "KEY", "api_secret": "SECRET"}, False) == (False, "LBank error 1710003: Invalid api key")
    net.routes.clear(); net.on("/api/v3/account/wallet-balance", lambda u, p: (_ for _ in ()).throw(ConnectionError("no route")))
    assert Lbank().check_account({"api_key": "KEY", "api_secret": "SECRET"}, False) == (False, "ConnectionError: no route")


def test_lbank_fetch_many_posts_chunks_of_100(net):
    def answer(url, p):
        syms = net.calls[-1]["body"]["symbols"]
        return Resp(200, {"code": 200, "data": {"list": [{"symbol": s, "bid1Price": "1", "bid1Size": "1", "ask1Price": "2", "ask1Size": "1"} for s in syms if s != "MISSING"]}})
    net.on("/api/v3/market/tickers", answer)
    markets = [BM(i, f"coin{i}_usdt", "https://api.lbank.test") for i in range(250)]
    out = Lbank().fetch_many(markets)
    assert len(net.calls) == 3 and [len(c["body"]["symbols"]) for c in net.calls] == [100, 100, 50]
    assert all(out[m["id"]]["ask"] == 2.0 for m in markets)
    net.calls.clear()
    out = Lbank().fetch_many([BM(1, "a_usdt", "https://api.lbank.test"), BM(2, "b_usdt", "https://api.lbank.test"), BM(3, "c_usdt", "https://api.lbank.test")])
    assert len(net.calls) == 1 and out[1]["bid"] == 1.0
    net.calls.clear()
    out = Lbank().fetch_many([BM(1, "a_usdt", "https://api.lbank.test"), BM(2, "MISSING", "https://api.lbank.test")])
    assert "lbank sends no quote for MISSING" in str(out[2])
    net.calls.clear(); net.routes.clear(); net.on("/api/v3/market/tickers", Resp(200, {"code": 1710012, "message": "Too many requests"}))
    out = Lbank().fetch_many([BM(1, "a_usdt", "https://api.lbank.test"), BM(2, "b_usdt", "https://api.lbank.test"), BM(3, "p_usdt", "https://api.lbank.test", "perp")])
    assert "1710012" in str(out[1]) and "1710012" in str(out[2]) and "spot markets only" in str(out[3]) and len(net.calls) == 1
    assert "p_usdt" not in net.calls[0]["body"]["symbols"]
