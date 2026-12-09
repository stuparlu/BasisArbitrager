"""Tokens (what a DEX trades) and the markets that name them: the API, the adapter lookup, the schema rules of migration 0007."""
import pytest

from backend.database import IntegrityError, tx
from . import helpers as H

WETH, WBTC, USDT = "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs", "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"


@pytest.fixture
def dex(fakes):
    """A Jupiter exchange on solana whose fake adapter knows three tokens, plus a bybit exchange."""
    fakes["jupiter"].token_info = {WETH: ("WETH", 8), WBTC: ("WBTC", 8), USDT: ("USDT", 6)}
    return dict(jup=H.exchange("jupiter", "dex"), by=H.exchange("bybit"))


def add(client, chain="solana", address=WETH): return client.post("/api/tokens", {"chain": chain, "address": address})


# ---- API
def test_add_token_fills_symbol_and_decimals_from_the_adapter(client, dex):
    s, t = add(client); assert s == 200 and (t["chain"], t["address"], t["symbol"], t["decimals"], t["enabled"], t["markets_count"]) == ("solana", WETH, "WETH", 8, True, 0)
    assert client.get("/api/tokens")[1][0]["id"] == t["id"]
    assert add(client)[0] == 400 and "already added" in add(client)[1]["detail"]                                      # unique per chain + address


def test_add_token_rejects_unknown_addresses_unknown_chains_and_bad_input(client, dex):
    s, r = add(client, address="NotAToken"); assert s == 400 and "does not know that token" in r["detail"]
    s, r = add(client, chain="arbitrum"); assert s == 400 and "no enabled DEX with an adapter on chain 'arbitrum'" in r["detail"]
    assert add(client, chain="X")[0] == 400 and add(client, address=" ")[0] == 400 and client.post("/api/tokens", {"chain": "solana"})[0] == 422
    from backend.repository import BAExchangesRepository as exchanges
    exchanges.update(dex["jup"].id, enabled=False); assert add(client)[0] == 400                                        # the DEX must be enabled to look a token up
    assert client.get("/api/tokens")[1] == []


def test_a_lookup_failure_is_a_bad_gateway(client, dex, fakes):
    def boom(api_base, address, chain=None): raise ConnectionError("down")
    fakes["jupiter"].describe_token = boom; assert add(client)[0] == 502


def test_patch_and_delete_token(client, dex):
    t = add(client)[1]
    s, r = client.patch(f"/api/tokens/{t['id']}", {"enabled": False}); assert s == 200 and r["enabled"] is False
    assert client.patch(f"/api/tokens/{t['id']}", {})[0] == 400 and client.patch("/api/tokens/999", {"enabled": True})[0] == 404
    assert client.delete(f"/api/tokens/{t['id']}")[0] == 200 and client.delete(f"/api/tokens/{t['id']}")[0] == 404 and client.get("/api/tokens")[1] == []


# ---- exchanges carry the chain
def test_exchange_chain_rules(client):
    s, e = client.post("/api/exchanges", {"name": "jup", "kind": "dex", "api_base": "https://x.test", "chain": " Solana "}); assert s == 200 and e["chain"] == "solana"
    assert client.post("/api/exchanges", {"name": "j2", "kind": "dex", "api_base": "https://x.test"})[0] == 400                 # a dex needs a chain
    assert client.post("/api/exchanges", {"name": "b2", "kind": "cex", "api_base": "https://x.test", "chain": "solana"})[0] == 400   # a cex has none
    assert client.post("/api/exchanges", {"name": "j3", "kind": "dex", "api_base": "https://x.test", "chain": "no way"})[0] == 400
    assert client.post("/api/exchanges", {"name": "b3", "kind": "cex", "api_base": "https://x.test"})[1]["chain"] is None


# ---- markets that name tokens
def dex_body(dex, base, quote, **extra): return dict(exchange_id=dex["jup"].id, market_type="dex", base_token_id=base, quote_token_id=quote, **extra)


def test_a_dex_market_names_its_two_tokens(client, dex):
    b, q = add(client, address=WBTC)[1], add(client, address=USDT)[1]
    s, p = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [dex_body(dex, b["id"], q["id"], fee_taker_bps=2)]}); assert s == 200
    m = p["markets"][0]; assert (m["market_symbol"], m["base_token_id"], m["quote_token_id"], m["symbol_label"], m["fee_taker_bps"]) == (None, b["id"], q["id"], "WBTC/USDT", 2.0)
    assert [x["markets_count"] for x in client.get("/api/tokens")[1]] == [1, 1]
    cex = client.post(f"/api/pairs/{p['id']}/markets", {"exchange_id": dex["by"].id, "market_type": "spot", "market_symbol": "BTCUSDT"})[1]["markets"][-1]
    assert (cex["market_symbol"], cex["base_token_id"], cex["symbol_label"]) == ("BTCUSDT", None, "BTCUSDT")
    s, r = client.delete(f"/api/tokens/{b['id']}"); assert s == 200
    assert [m["market_type"] for m in client.get("/api/pairs")[1][0]["markets"]] == ["spot"]                                   # deleting a token deleted the market that traded it


@pytest.mark.parametrize("make,msg", [
    (lambda d, b, q: dex_body(d, b, b), "must differ"),
    (lambda d, b, q: dex_body(d, b, None), "quote_token_id is required"),
    (lambda d, b, q: dex_body(d, 999, q), "token 999 not found"),
    (lambda d, b, q: dict(dex_body(d, b, q), market_symbol="X"), "named by its two tokens"),
    (lambda d, b, q: dict(exchange_id=d["by"].id, market_type="dex", base_token_id=b, quote_token_id=q), "not a dex"),
    (lambda d, b, q: dict(exchange_id=d["by"].id, market_type="spot", market_symbol="BTCUSDT", base_token_id=b), "tokens belong to a dex market only"),
])
def test_dex_market_validation_errors(client, dex, make, msg):
    b, q = add(client, address=WBTC)[1]["id"], add(client, address=USDT)[1]["id"]
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [make(dex, b, q)]}); assert s in (400, 404) and msg in r["detail"], r
    assert client.get("/api/pairs")[1] == []                                                                                    # nothing saved


def test_tokens_must_be_enabled_and_on_the_exchanges_chain(client, dex, fakes):
    b, q = add(client, address=WBTC)[1], add(client, address=USDT)[1]
    client.patch(f"/api/tokens/{q['id']}", {"enabled": False})
    s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [dex_body(dex, b["id"], q["id"])]}); assert s == 400 and "disabled" in r["detail"]
    client.patch(f"/api/tokens/{q['id']}", {"enabled": True})
    other = H.exchange("jupiter2", "dex", chain="ethereum"); fakes["jupiter2"] = fakes["jupiter"]
    from backend.engine import exchange as adapters; adapters.ADAPTERS["jupiter2"] = fakes["jupiter"]
    try:
        s, r = client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [dict(dex_body(dex, b["id"], q["id"]), exchange_id=other.id)]}); assert s == 400 and "is on solana" in r["detail"]
    finally: adapters.ADAPTERS.pop("jupiter2")


# ---- migration 0008: the Jupiter settings become dex.jupiter.*
def test_migration_0008_renames_and_drops_the_old_jupiter_overrides():
    import pathlib
    sql = (pathlib.Path(__file__).resolve().parents[2] / "data/migrations/postgres/0008_dex_settings.sql").read_text()
    sql = "\n".join(l for l in sql.splitlines() if not l.startswith("--"))
    with tx() as c:
        for k, v in [("jupiter.quote_usd", "700"), ("jupiter.max_attempts", "5"), ("jupiter.ladder_usd", "100"), ("jupiter.slippage_bps", "10"), ("book.ttl_quotes_s", "3"), ("collector.interval_s", "30")]:
            c.execute("INSERT INTO settings(key, value, updated_at) VALUES(?,?,1)", (k, v))
        for stmt in [x.strip() for x in sql.split(";") if x.strip()]: c.execute(stmt)
        rows = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}
    assert rows == {"dex.jupiter.quote_usd": "700", "dex.jupiter.max_attempts": "5", "collector.interval_s": "30"}


# ---- schema rules (migration 0007)
def run(sql, *a):
    with tx() as c: c.execute(sql, a)


def test_schema_rejects_markets_that_break_the_identity_rule(dex):
    from backend.repository import BAPairsRepository as pair_repo
    p = pair_repo.add("A", "B"); j, by = dex["jup"].id, dex["by"].id
    b, q = H.token("solana", "AAA").id, H.token("solana", "BBB").id
    ins = "INSERT INTO pair_markets(pair_id, exchange_id, market_type, market_symbol, base_token_id, quote_token_id, created_at) VALUES(?,?,?,?,?,?,1)"
    run(ins, p.id, j, "dex", None, b, q); run(ins, p.id, by, "spot", "SYM", None, None)                                        # both valid forms
    for args in [(j, "dex", "SYM", b, q), (j, "dex", None, b, None), (j, "dex", None, None, None), (j, "dex", None, b, b), (by, "perp", None, None, None), (by, "perp", "SYM", b, None)]:
        with pytest.raises(IntegrityError): run(ins, p.id, *args)


def test_schema_rejects_a_token_from_another_chain_and_a_chain_on_a_cex(dex):
    from backend.repository import BAPairsRepository as pair_repo
    p = pair_repo.add("A", "B"); sol, eth = H.token("solana", "AAA").id, H.token("ethereum", "EEE").id
    with pytest.raises(IntegrityError, match="not on the chain"): run("INSERT INTO pair_markets(pair_id, exchange_id, market_type, base_token_id, quote_token_id, created_at) VALUES(?,?,'dex',?,?,1)", p.id, dex["jup"].id, sol, eth)
    with pytest.raises(IntegrityError): run("INSERT INTO exchanges(name, kind, api_base, chain, created_at) VALUES('c','cex','u','solana',1)")
    with pytest.raises(IntegrityError): run("INSERT INTO exchanges(name, kind, api_base, created_at) VALUES('d','dex','u',1)")
    with pytest.raises(IntegrityError): run("INSERT INTO tokens(chain, address, symbol, decimals, created_at) VALUES('solana','AAA','X',1,1)")    # unique per chain + address
    with pytest.raises(IntegrityError): run("INSERT INTO tokens(chain, address, symbol, decimals, created_at) VALUES('Sol ana','Z','X',1,1)")
    with pytest.raises(IntegrityError): run("INSERT INTO tokens(chain, address, symbol, decimals, created_at) VALUES('solana','Y','X',99,1)")


def test_tokens_round_trip_through_backup_and_load(client, dex):
    import io
    from backend.service import BADatabaseService as service
    b, q = add(client, address=WBTC)[1], add(client, address=USDT)[1]
    client.post("/api/pairs", {"base": "BTC", "quote": "USDT", "markets": [dex_body(dex, b["id"], q["id"])]})
    data = b"".join(service.backup_stream()); r = service.load(io.BytesIO(data))["loaded"]; assert r["tokens"] == 2 and r["pair_markets"] == 1
    client.relogin()                                                                                                            # the load ended the session
    m = client.get("/api/pairs")[1][0]["markets"][0]; assert (m["symbol_label"], m["market_symbol"]) == ("WBTC/USDT", None)
