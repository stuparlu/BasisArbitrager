"""The three EVM aggregators (KyberSwap, Velora, OpenOcean): request shapes, replies, errors, rate-limit hints, token lookups and the chain rules.
Network replies are stubbed with the shapes measured on the live APIs (docs/dex-arbitrage-plan.md D3)."""
import pytest

from backend.engine.exchanges.kyberswap import KyberSwap
from backend.engine.exchanges.openocean import OpenOcean
from backend.engine.exchanges.velora import Velora
from backend.service import settings as settings_service
from . import helpers as H
from .test_adapters import Resp, net                                                      # noqa: F401  (the `net` fixture replaces requests.get)

W, U = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
MIXED_W = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def market(base, chain="ethereum"): return dict(api_base=base, market_type="dex", chain=chain, base_address=W, base_decimals=18, quote_address=U, quote_decimals=6)


def kyber_net(net, sell=1460.0, buy=1462.0, routes=True):
    """KyberSwap: both sides carry their USD value; a sell quotes 1 WETH-sized in, a buy quotes USDC in."""
    def routes_(url, p):
        if not routes: return Resp(400, dict(code=4008, message="route not found"))
        amt = int(p["amountIn"])
        if p["tokenIn"] == W: out = amt / 1e18 * sell * 1e6; return Resp(200, dict(code=0, data=dict(routeSummary=dict(amountIn=str(amt), amountOut=str(int(out)), amountInUsd=str(amt / 1e18 * 1460.0), amountOutUsd=str(out / 1e6)))))
        out = amt / 1e6 / buy * 1e18; return Resp(200, dict(code=0, data=dict(routeSummary=dict(amountIn=str(amt), amountOut=str(int(out)), amountInUsd=str(amt / 1e6), amountOutUsd=str(out / 1e18 * 1460.0)))))
    net.on("/api/v1/routes", routes_)


def test_kyberswap_quotes_on_the_chain_path_and_sizes_from_the_replies(net):
    kyber_net(net); q = KyberSwap().fetch(market("https://kyber.test", "base"))
    assert q["bid"] == pytest.approx(1460.0, rel=1e-6) and q["ask"] == pytest.approx(1462.0, rel=1e-6) and q["route"] == "kyberswap aggregated"
    assert all(c["url"] == "https://kyber.test/base/api/v1/routes" for c in net.calls) and len(net.calls) == 3                      # probe + sell + buy
    assert net.calls[0]["params"] == dict(tokenIn=W, tokenOut=U, amountIn=10 ** 16)                                                    # probe: 0.01 WETH
    assert int(net.calls[1]["params"]["amountIn"]) == pytest.approx(500 / 1460.0 * 1e18, rel=1e-3) and int(net.calls[2]["params"]["amountIn"]) == 500 * 10 ** 6


def test_kyberswap_no_route_wrong_chain_and_the_rate_limit_hint(net):
    kyber_net(net, routes=False)
    assert KyberSwap().quote_swap("https://k", W, U, 1, "ethereum") is None and net.sleeps == []                                      # a 4xx is 'no route', no retry
    with pytest.raises(ValueError, match="no chain 'solana'"): KyberSwap().quote_swap("https://k", W, U, 1, "solana")
    net.routes.clear(); ok = Resp(200, dict(data=dict(routeSummary=dict(amountIn="1", amountOut="2"))))
    net.on("/routes", [Resp(429, headers={"x-ratelimit-reset-after": "7"}), Resp(429), Resp(500), ok]); settings_service.update({"dex.kyberswap.max_attempts": 4})
    assert KyberSwap().quote_swap("https://k", W, U, 1, "ethereum").amount_out == 2 and net.sleeps == [7.0, 2.0, 3.0]               # the venue's own wait, then the step backoff (1 s x attempt)


def test_kyberswap_describe_token(net):
    net.on("ks-setting", Resp(200, dict(data=dict(tokens=[dict(address="0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee", symbol="ETH", decimals=18), dict(address=U, symbol="USDC", decimals=6)]))))
    assert KyberSwap().describe_token("https://k", U.upper().replace("0X", "0x"), "ethereum") == ("USDC", 6)
    assert net.calls[0]["params"] == dict(chainIds=1, query=U.upper().replace("0X", "0x").lower())
    with pytest.raises(ValueError, match="does not know"): KyberSwap().describe_token("https://k", W, "ethereum")
    with pytest.raises(ValueError, match="no chain"): KyberSwap().describe_token("https://k", W, "solana")


def velora_net(net, sell=1460.0, buy=1462.0, routes=True, fee_bps=1.0):
    def prices(url, p):
        if not routes: return Resp(400, dict(error="ESTIMATED_LOSS_GREATER_THAN_MAX_IMPACT"))
        amt = int(p["amount"])
        if p["srcToken"] == W:
            out = int(amt / 1e18 * sell * 1e6); return Resp(200, dict(priceRoute=dict(srcAmount=str(amt), srcDecimals=18, destDecimals=6, destAmount=str(out), destAmountAfterFee=str(int(out * (1 - fee_bps / 1e4))), srcUSD="1460.0", destUSD="1.0",
                                                                                   bestRoute=[dict(swaps=[dict(swapExchanges=[dict(exchange="metric-v1")])])])))
        out = int(amt / 1e6 / buy * 1e18); return Resp(200, dict(priceRoute=dict(srcAmount=str(amt), srcDecimals=6, destDecimals=18, destAmount=str(out), srcUSD="1.0", destUSD="1460.0", bestRoute=[])))
    net.on("/prices", prices)


def test_velora_uses_the_chain_id_the_amount_after_fee_and_its_own_usd_values(net):
    velora_net(net); q = Velora().fetch(market("https://velora.test", "arbitrum"))
    assert q["bid"] == pytest.approx(1460.0 * (1 - 1e-4), rel=1e-6) and q["ask"] == pytest.approx(1462.0, rel=1e-6)                       # the sell side keeps its fee, the buy quote has none
    assert all(c["url"] == "https://velora.test/prices" and c["params"]["network"] == 42161 and c["params"]["side"] == "SELL" for c in net.calls)
    assert "srcDecimals" not in net.calls[0]["params"] and "metric-v1" in q["route"]
    one = Velora().quote_swap("https://v", W, U, 10 ** 18, "ethereum"); assert one.fee_bps == 1.0 and one.in_usd == pytest.approx(1460.0) and one.out_usd == pytest.approx(1460.0 * 0.9999, rel=1e-4)


def test_velora_no_route_and_describe_token(net):
    velora_net(net, routes=False); assert Velora().quote_swap("https://v", W, U, 1, "base") is None
    with pytest.raises(RuntimeError, match="no swap route"): Velora().fetch(market("https://v"))
    net.routes.clear(); net.on("/tokens/8453", Resp(200, dict(tokens=[dict(address=MIXED_W, symbol="WETH", decimals=18)])))
    assert Velora().describe_token("https://v", W, "base") == ("WETH", 18) and net.calls[-1]["url"] == "https://v/tokens/8453"
    with pytest.raises(ValueError, match="does not list"): Velora().describe_token("https://v", U, "base")


def openocean_net(net, sell=1460.0, buy=1462.0, code=200):
    def quote(url, p):
        amt = int(p["amountDecimals"])
        if code != 200: return Resp(200, dict(code=code, error="Quote api error"))
        if p["inTokenAddress"] == W: out = int(amt / 1e18 * sell * 1e6); inn, o = dict(decimals=18, usd="1460"), dict(decimals=6, usd="1.0")
        else: out = int(amt / 1e6 / buy * 1e18); inn, o = dict(decimals=6, usd="1.0"), dict(decimals=18, usd="1460")
        return Resp(200, dict(code=200, data=dict(inAmount=str(amt), outAmount=str(out), inToken=inn, outToken=o, price_impact="-0.95%")))
    net.on("/quote", quote)


def test_openocean_quotes_by_chain_id_and_values_sides_from_token_prices(net):
    openocean_net(net); q = OpenOcean().fetch(market("https://oo.test", "bsc"))
    assert q["bid"] == pytest.approx(1460.0, rel=1e-6) and q["ask"] == pytest.approx(1462.0, rel=1e-6) and q["impact_bps"] == 95.0           # '-0.95%' -> 95 bps (the venue's own figure)
    assert all(c["url"] == "https://oo.test/v4/56/quote" and c["params"]["gasPriceDecimals"] == 10 ** 9 for c in net.calls)


def test_openocean_a_body_error_is_no_route_and_token_lookup(net):
    openocean_net(net, code=500); assert OpenOcean().quote_swap("https://o", W, U, 1, "ethereum") is None
    net.routes.clear(); net.on("/tokenList", Resp(200, dict(data=[dict(address=U, symbol="USDC", decimals=6)])))
    assert OpenOcean().describe_token("https://o", U, "polygon") == ("USDC", 6) and net.calls[-1]["url"] == "https://o/v4/137/tokenList"
    with pytest.raises(ValueError, match="does not list"): OpenOcean().describe_token("https://o", W, "polygon")


# ---- shared EVM rules
def test_evm_addresses_are_validated_and_stored_lower_case():
    for a in (KyberSwap(), Velora(), OpenOcean()):
        assert a.valid_address(MIXED_W) and not a.valid_address("0x123") and not a.valid_address("So11111111111111111111111111111111111111112") and not a.valid_address(None)
        assert a.normalize_address(MIXED_W) == W and set(a.chains) == {"ethereum", "arbitrum", "base", "bsc", "polygon"}


def test_a_token_is_looked_up_at_the_one_named_exchange_and_nowhere_else(client, fakes):
    k, v = H.exchange("kyberswap", "dex", chain="ethereum"), H.exchange("velora", "dex", chain="ethereum")
    asked = []
    def knows(name, answer):
        def d(api, a, chain=None):
            asked.append(name)
            if answer is None: raise ValueError(f"{name} does not know that token address")
            return answer
        return d
    fakes["kyberswap"].describe_token = knows("kyberswap", None); fakes["velora"].describe_token = knows("velora", ("WETH", 18))
    for n in ("kyberswap", "velora"):
        fakes[n].valid_address = lambda a: a.startswith("0x") and len(a) == 42; fakes[n].normalize_address = lambda a: a.lower()
    post = lambda **b: client.post("/api/tokens", dict(chain="ethereum", address=MIXED_W, **b))
    s, r = post(); assert s == 400 and "several DEXes" in r["detail"] and "kyberswap" in r["detail"] and asked == []                       # two DEXes on the chain: the caller must say which, nobody is asked
    s, r = post(exchange_id=k.id); assert s == 400 and "kyberswap does not know" in r["detail"] and asked == ["kyberswap"]               # the named venue said no: that is the answer, velora is NOT tried
    s, r = post(exchange_id=v.id); assert s == 200 and (r["address"], r["symbol"]) == (W, "WETH") and asked == ["kyberswap", "velora"]      # stored lower case
    assert post(exchange_id=v.id)[0] == 400 and "already added" in post(exchange_id=v.id)[1]["detail"]                                    # the same token in another spelling is the same token
    assert client.post("/api/tokens", dict(chain="ethereum", address="0x12", exchange_id=v.id))[0] == 400
    s, r = client.post("/api/tokens", dict(chain="solana", address=MIXED_W, exchange_id=v.id)); assert s == 400 and "not an enabled DEX" in r["detail"]    # an exchange of another chain
    from backend.repository import exchanges as repo
    repo.update(k.id, enabled=False); fakes["velora"].describe_token = knows("velora", ("USDC", 6)); asked.clear()
    s, r = client.post("/api/tokens", dict(chain="ethereum", address=U)); assert s == 200 and asked == ["velora"]                         # one enabled DEX left: it is the one asked


def test_an_exchange_row_may_only_name_a_chain_its_adapter_quotes(client, monkeypatch):
    from backend.engine import exchanges as adapters
    monkeypatch.setitem(adapters.ADAPTERS, "kyberswap", KyberSwap()); monkeypatch.setitem(adapters.ADAPTERS, "jupiter", __import__("backend.engine.exchanges.jupiter", fromlist=["Jupiter"]).Jupiter())
    s, r = client.post("/api/exchanges", dict(name="kyberswap", kind="dex", api_base="https://aggregator-api.kyberswap.com", chain="solana"))
    assert s == 400 and "cannot quote chain 'solana'" in r["detail"] and "ethereum" in r["detail"]
    assert client.post("/api/exchanges", dict(name="kyberswap", kind="dex", api_base="https://aggregator-api.kyberswap.com", chain="base"))[0] == 200
    eid = client.get("/api/exchanges")[1][0]["id"]; assert client.patch(f"/api/exchanges/{eid}", dict(chain="solana"))[0] == 400 and client.patch(f"/api/exchanges/{eid}", dict(chain="arbitrum"))[0] == 200
    assert client.post("/api/exchanges", dict(name="jupiter", kind="dex", api_base="https://api.jup.ag", chain="ethereum"))[0] == 400
