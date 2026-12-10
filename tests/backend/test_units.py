"""Small pieces: input validation, entity mapping, constraint-error wording, the adapter base class and the Postgres row contract."""
import pytest

from backend import database as db
from backend.database import tx
from backend.engine.exchange.common import BAExchange as Exchange
from backend.entity import Exchange as ExchangeEntity
from backend.engine.opportunity.crossexchange.BACrossExchangeOpportunity import BACrossExchangeOpportunity
from backend.repository.BARepositoryUtil import need, now, readable
from backend.service import BAValidationService as v
from . import helpers as H


def test_text():
    assert v.text("  hi ", "name") == "hi"
    for bad in (None, "", "   "):
        with pytest.raises(ValueError, match="name is required"): v.text(bad, "name")
    with pytest.raises(ValueError, match="too long"): v.text("x" * 65, "name")
    assert v.text("x" * 10, "name", 10) == "x" * 10


def test_url():
    assert v.url(" https://a.b/c/// ") == "https://a.b/c" and v.url("http://x") == "http://x"
    for bad in ("ftp://x", "x.com", "", None):
        with pytest.raises(ValueError): v.url(bad)
    with pytest.raises(ValueError, match="too long"): v.url("https://" + "a" * 200)


def test_kind_and_exchange_ids():
    assert v.kind("cex") == "cex" and v.kind("dex") == "dex"
    with pytest.raises(ValueError): v.kind("CEX")
    assert v.exchange_ids([3, 1, 3, 2]) == [1, 2, 3]
    for bad in ([], None, "1", [True], [1.0], ["1"], [None], 5):
        with pytest.raises(ValueError, match="non-empty list"): v.exchange_ids(bad)


def test_entity_from_row_maps_columns_and_bools():
    e = H.exchange("bybit"); row = {"id": 1, "name": "x", "kind": "cex", "api_base": "u", "enabled": 1, "created_at": 5, "accounts_count": 2, "markets_count": 3, "extra": "ignored"}
    class R(dict):
        def keys(self): return list(super().keys())
    x = ExchangeEntity.from_row(R(row)); assert x.enabled is True and x.accounts_count == 2 and x.fetcher is False and not hasattr(x, "extra")
    assert ExchangeEntity.from_row(R(dict(row, enabled=0))).enabled is False
    w = BACrossExchangeOpportunity({"id": 1, "user_id": 1, "pair_id": 1, "min_net_bps": 1.0, "enabled": 1, "created_at": 1,
                                      "pair": "BTC/USDT", "exchange_ids": [1, 2]}); assert w.exchange_ids == [1, 2] and w.enabled is True and w.min_gap_bps == 1.0


def test_need_and_now():
    with tx() as c:
        assert need(c, "users", 1)["username"] == "admin"
        with pytest.raises(LookupError, match="user 99 not found"): need(c, "users", 99)
    assert abs(now() - H.now_ms()) < 2000


def test_constraint_errors_are_readable():
    H.exchange("bybit")
    def err(sql, *a):
        try:
            with tx() as c: c.execute(sql, a)
        except db.DatabaseError as e: return str(readable(e))
        raise AssertionError("no error")
    assert err("INSERT INTO exchanges(name, kind, api_base, created_at) VALUES('bybit','cex','u',1)").startswith("duplicate")
    assert "references a row that does not exist" in err("INSERT INTO accounts(user_id, exchange_id, label, created_at) VALUES(99, 99, 'x', 1)")
    assert err("INSERT INTO pairs(base_symbol, quote_symbol, created_at) VALUES('A','A',1)")             # CHECK(base <> quote): some readable message
    assert isinstance(readable(db.DatabaseError("boom")), ValueError)


def test_adapter_base_class_defaults():
    class Dummy(Exchange):
        name = "dummy"
        def fetch(self, m): return {}
        def book(self, m, depth): return {}
        def validate(self, ex, t, s, q): pass
    assert Dummy().check_account({}, False) == (False, "no connection test for 'dummy' yet")
    with pytest.raises(TypeError): Exchange()                                                    # abstract


def test_rows_support_name_index_dict_and_keys():
    with tx() as c:
        r = c.execute("SELECT id, username FROM users").fetchone()
        assert r["username"] == "admin" and r[1] == "admin" and r[0] == 1 and list(r.keys()) == ["id", "username"] and dict(r) == {"id": 1, "username": "admin"}
        assert c.execute("SELECT id FROM users WHERE (? IS NULL OR id=?)", (None, None)).fetchall()                # '? IS NULL' works with untyped parameters on both engines
        cur = c.execute("INSERT INTO users(username, created_at) VALUES(?,?)", ("bob", 1)); assert cur.lastrowid > 1
        assert c.execute("UPDATE users SET created_at=2 WHERE username='bob'").rowcount == 1
        assert c.execute("DELETE FROM users WHERE username='nobody'").rowcount == 0
        c.execute("SELECT 'a%b'"); assert c.execute("SELECT 'x' || ?", ("%",)).fetchone()[0] == "x%"            # a literal % must not break parameter formatting
