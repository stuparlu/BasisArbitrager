"""Users, exchanges, accounts and credentials: services and their HTTP API."""
import pytest

from backend.repository import BAAccountsRepository as accounts_repo
from backend.service import BAAccountsService as accounts, BAExchangesService as exchanges, BAUsersService as users
from . import helpers as H
from .conftest import D


# ---- users
def test_first_start_has_only_admin(client):
    s, rows = client.get("/api/users")
    assert s == 200 and [(u["id"], u["username"], u["accounts_count"], u["watchlist_count"]) for u in rows] == [(1, "admin", 0, 0)]


def test_user_lifecycle(client):
    s, u = client.post("/api/users", {"username": "  bob  "}); assert s == 200 and u["username"] == "bob" and u["id"] > 1     # trimmed
    assert client.post("/api/users", {"username": "bob"}) == (400, D("user 'bob' already exists"))
    assert client.post("/api/users", {"username": "   "})[0] == 400
    assert client.post("/api/users", {"username": "x" * 65})[0] == 400
    assert client.post("/api/users", {"name": "old-field"})[0] == 422                                                     # the field is `username` now
    assert client.patch(f"/api/users/{u['id']}", {"username": "robert"}) [0] == 200 and client.get("/api/users")[1][-1]["username"] == "robert"
    assert client.patch(f"/api/users/{u['id']}", {"username": "admin"})[0] == 400
    assert client.patch("/api/users/999", {"username": "z"})[0] == 404
    assert client.delete(f"/api/users/{u['id']}") == (200, {"deleted": u["id"]})
    assert client.delete(f"/api/users/{u['id']}")[0] == 404


def test_user_counts_and_cascade(client, fakes):
    w = H.world(); bob = users.add_user("bob")
    H.watch(w["pair"], [w["ex_a"]], user_id=bob.id); accounts.add_account(bob.id, w["ex_a"], "main")
    row = [u for u in users.list_users() if u.id == bob.id][0]
    assert (row.accounts_count, row.watchlist_count) == (1, 1)
    users.delete_user(bob.id)
    assert accounts.list_accounts(bob.id) == []


# ---- exchanges
def test_exchange_validation_and_normalisation(client):
    s, e = client.post("/api/exchanges", {"name": " OKX ", "kind": "cex", "api_base": "https://www.okx.com/"})
    assert s == 200 and e["name"] == "okx" and e["api_base"] == "https://www.okx.com" and e["fetcher"] is False and e["enabled"] is True
    assert client.post("/api/exchanges", {"name": "okx", "kind": "cex", "api_base": "https://x"})[0] == 400                   # duplicate
    for body in ({"name": "", "kind": "cex", "api_base": "https://x"}, {"name": "a b", "kind": "cex", "api_base": "https://x"},
                 {"name": "x" * 33, "kind": "cex", "api_base": "https://x"}, {"name": "ok", "kind": "swap", "api_base": "https://x"},
                 {"name": "ok", "kind": "cex", "api_base": "ftp://x"}, {"name": "ok", "kind": "cex", "api_base": ""}):
        assert client.post("/api/exchanges", body)[0] == 400, body
    assert client.post("/api/exchanges", {"name": "ok"})[0] == 422


def test_exchange_fetcher_flag_follows_the_adapters(client):
    for n in ("bybit", "foo"): client.post("/api/exchanges", {"name": n, "kind": "cex", "api_base": "https://x"})
    assert {e["name"]: e["fetcher"] for e in client.get("/api/exchanges")[1]} == {"bybit": True, "foo": False}


def test_an_exchange_row_may_only_name_the_chain_its_adapter_quotes(client, monkeypatch):
    from backend.engine import exchange as adapters
    from backend.engine.exchange.dex.jupiter import BAJupiter
    monkeypatch.setitem(adapters.ADAPTERS, "jupiter", BAJupiter())                            # the fakes declare no chains; the real adapter does
    s, r = client.post("/api/exchanges", dict(name="jupiter", kind="dex", api_base="https://api.jup.ag", chain="ethereum"))
    assert s == 400 and "cannot quote chain 'ethereum'" in r["detail"] and "solana" in r["detail"]                     # jupiter quotes solana only
    assert client.post("/api/exchanges", dict(name="jupiter", kind="dex", api_base="https://api.jup.ag", chain="solana"))[0] == 200


def test_exchange_patch_and_delete_with_counts(client):
    w = H.world(); accounts.add_account(1, w["ex_a"], "main")
    row = {e["name"]: e for e in client.get("/api/exchanges")[1]}["bybit"]
    assert (row["accounts_count"], row["markets_count"]) == (1, 1)
    assert client.patch(f"/api/exchanges/{w['ex_a']}", {"enabled": False, "api_base": "https://new.test/", "kind": "dex"})[0] == 400          # a dex needs its chain
    assert client.patch(f"/api/exchanges/{w['ex_a']}", {"kind": "cex", "chain": "solana"})[0] == 400                            # a cex has none
    assert client.patch(f"/api/exchanges/{w['ex_a']}", {"enabled": False, "api_base": "https://new.test/", "kind": "dex", "chain": "Solana"})[0] == 200
    e = [x for x in client.get("/api/exchanges")[1] if x["id"] == w["ex_a"]][0]
    assert (e["enabled"], e["api_base"], e["kind"], e["chain"]) == (False, "https://new.test", "dex", "solana")
    assert client.patch(f"/api/exchanges/{w['ex_a']}", {"kind": "cex"})[0] == 200 and client.get("/api/exchanges")[1][0]["chain"] is None
    assert client.patch(f"/api/exchanges/{w['ex_a']}", {"kind": "bad"})[0] == 400
    assert client.patch("/api/exchanges/999", {"enabled": True})[0] == 404
    assert client.delete(f"/api/exchanges/{w['ex_a']}")[0] == 200
    assert accounts.list_accounts() == [] and len(client.get("/api/pairs")[1][0]["markets"]) == 1                          # its account and market went with it
    assert client.delete("/api/exchanges/999")[0] == 404


# ---- accounts
def test_account_lifecycle(client):
    e = H.exchange("bybit")
    s, a = client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": " main ", "is_demo": True})
    assert s == 200 and (a["label"], a["is_demo"], a["enabled"], a["user"], a["exchange"], a["credential_keys"]) == ("main", True, True, "admin", "bybit", [])
    assert client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": "main"})[0] == 400                      # same label twice
    assert client.post("/api/accounts", {"user_id": 99, "exchange_id": e.id, "label": "x"})[0] == 404
    assert client.post("/api/accounts", {"user_id": 1, "exchange_id": 99, "label": "x"})[0] == 404
    assert client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": ""})[0] == 400
    assert client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": "x" * 41})[0] == 400
    s, b = client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": "second"})
    assert client.patch(f"/api/accounts/{b['id']}", {"label": "main"})[0] == 400
    s, b2 = client.patch(f"/api/accounts/{b['id']}", {"label": "renamed", "is_demo": True, "enabled": False})
    assert (s, b2["label"], b2["is_demo"], b2["enabled"]) == (200, "renamed", True, False)
    assert [x["label"] for x in client.get("/api/accounts?user_id=1")[1]] == ["main", "renamed"]
    assert client.get("/api/accounts?user_id=2")[1] == []
    assert client.delete(f"/api/accounts/{b['id']}")[0] == 200 and client.delete(f"/api/accounts/{b['id']}")[0] == 404
    assert client.patch("/api/accounts/999", {"label": "z"})[0] == 404


def test_credentials_never_leave_the_api(client):
    e = H.exchange("bybit"); a = client.post("/api/accounts", {"user_id": 1, "exchange_id": e.id, "label": "main"})[1]
    s, acc = client.put(f"/api/accounts/{a['id']}/credentials", {"credentials": {"api_key": "KEY123", "api_secret": "SECRET456"}})
    assert s == 200 and acc["credential_keys"] == ["api_key", "api_secret"]
    for url in (f"/api/accounts?user_id=1", "/api/accounts", f"/api/accounts/{a['id']}/credentials"):
        s, body = client.get(url)
        assert "KEY123" not in str(body) and "SECRET456" not in str(body)
    assert client.put(f"/api/accounts/{a['id']}/credentials", {"credentials": {"api_key": "NEWKEY"}})[1]["credential_keys"] == ["api_key", "api_secret"]    # upsert keeps others
    assert accounts_repo.get_credentials(a["id"])["credentials"] == {"api_key": "NEWKEY", "api_secret": "SECRET456"}                       # internal use only
    assert client.put(f"/api/accounts/{a['id']}/credentials", {"credentials": {}})[0] == 400
    assert client.put(f"/api/accounts/{a['id']}/credentials", {"credentials": {"k": "  "}})[0] == 400
    assert client.put(f"/api/accounts/{a['id']}/credentials", {"credentials": {" ": "v"}})[0] == 400
    assert client.put("/api/accounts/999/credentials", {"credentials": {"k": "v"}})[0] == 404
    assert client.delete(f"/api/accounts/{a['id']}/credentials/api_secret")[1]["credential_keys"] == ["api_key"]
    assert client.delete(f"/api/accounts/{a['id']}/credentials/api_secret")[0] == 404


def test_get_credentials_by_exchange_and_enabled_only(client):
    e = H.exchange("bybit"); a = accounts.add_account(1, e.id, "main"); accounts.set_credentials(a.id, {"api_key": "k"})
    assert accounts_repo.get_credentials(exchange="bybit")["id"] == a.id and accounts_repo.get_credentials(exchange="bybit", user_id=2) is None
    assert accounts_repo.get_credentials() is None
    accounts.patch_account(a.id, enabled=False)
    assert accounts_repo.get_credentials(a.id) is None                                  # a disabled account gives nothing


def test_connection_test(client, fakes):
    bybit = H.exchange("bybit"); other = H.exchange("kraken")
    a = accounts.add_account(1, bybit.id, "main")
    s, r = client.post(f"/api/accounts/{a.id}/test"); assert (s, r["ok"]) == (200, False)           # no credentials yet
    accounts.set_credentials(a.id, {"api_key": "k"})
    assert client.post(f"/api/accounts/{a.id}/test")[1] == {"ok": True, "detail": "fake check"}
    b = accounts.add_account(1, other.id, "main")
    r = client.post(f"/api/accounts/{b.id}/test")[1]; assert r["ok"] is False and "no connection test" in r["detail"]
    accounts.patch_account(a.id, enabled=False)
    assert client.post(f"/api/accounts/{a.id}/test")[0] == 404 and client.post("/api/accounts/999/test")[0] == 404
