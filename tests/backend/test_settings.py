"""Settings: the registry (entity), the key/value store (repository), the admin service and its API."""
import pytest

from backend.database import tx
from backend.entity import BY_KEY, SETTINGS, Setting
from backend.repository import BASettingsRepository as repo
from backend.service import BASettingsService as service


def stored():
    with tx() as c: return {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings")}


# ---- registry
def test_registry_is_consistent():
    keys = [s.key for s in SETTINGS]
    assert len(keys) == len(set(keys)) and len(keys) >= 30
    for s in SETTINGS:
        assert s.type in ("int", "float", "bool", "choice") and s.group and s.label and s.help or s.type == "bool"
        if s.type == "choice": assert s.choices and s.default in s.choices, s.key     # a choice only accepts its own values
        assert s.parse(s.dump(s.default)) == s.default, s.key                 # what is stored reads back as the default
        if s.type in ("int", "float"): assert s.min <= s.default <= s.max, s.key


@pytest.mark.parametrize("key,raw,expected", [
    ("collector.interval_s", 20, 20), ("collector.interval_s", "20", 20), ("collector.interval_s", 20.0, 20),
    ("fee.default_spot_bps", "12.5", 12.5), ("fee.default_spot_bps", 0, 0.0),
    ("collector.enabled", True, True), ("collector.enabled", "1", True), ("collector.enabled", "off", False), ("collector.enabled", "False", False),
])
def test_parse_accepts(key, raw, expected):
    assert BY_KEY[key].parse(raw) == expected


@pytest.mark.parametrize("key,raw,msg", [
    ("collector.interval_s", 4, "between 5 and 3600"), ("collector.interval_s", 3601, "between"), ("collector.interval_s", 7.5, "whole number"),
    ("collector.interval_s", "abc", "whole number"), ("collector.interval_s", True, "whole number"), ("collector.interval_s", None, "whole number"),
    ("collector.interval_s", float("nan"), "whole number"), ("fee.default_spot_bps", -1, "between"), ("fee.default_spot_bps", "x", "a number"),
    ("collector.enabled", "maybe", "true or false"),
])
def test_parse_rejects(key, raw, msg):
    with pytest.raises(ValueError, match=msg): BY_KEY[key].parse(raw)



def test_set_many_stores_overrides_and_drops_defaults():
    repo.set_many({"collector.interval_s": 30, "fee.default_perp_bps": 7.5, "collector.enabled": True, "dex.jupiter.quote_usd": 250.5})
    assert stored() == {"collector.interval_s": "30", "fee.default_perp_bps": "7.5", "collector.enabled": "1", "dex.jupiter.quote_usd": "250.5"}
    assert repo.value("collector.interval_s") == 30 and repo.value("collector.enabled") is True and repo.value("dex.jupiter.quote_usd") == 250.5
    repo.set_many({"collector.interval_s": 10})                               # equal to the default: the row goes away
    assert "collector.interval_s" not in stored() and repo.value("collector.interval_s") == 10


def test_reset_and_reset_of_unset_key():
    repo.set_many({"collector.interval_s": 30}); repo.reset("collector.interval_s")
    assert stored() == {} and repo.value("collector.interval_s") == 10
    repo.reset("collector.interval_s")                                        # resetting what is not set is harmless


def test_cache_is_refreshed_on_write_and_by_invalidate():
    assert repo.value("collector.interval_s") == 10
    with tx() as c: c.execute("INSERT INTO settings(key, value) VALUES('collector.interval_s','99')")
    assert repo.value("collector.interval_s") == 10                           # still the cached value
    repo.invalidate(); assert repo.value("collector.interval_s") == 99


def test_unknown_or_unparsable_stored_rows_are_ignored():
    with tx() as c:
        c.execute("INSERT INTO settings(key, value) VALUES('removed.setting','1')")
        c.execute("INSERT INTO settings(key, value) VALUES('collector.interval_s','not-a-number')")
        c.execute("INSERT INTO settings(key, value) VALUES('collector.history_days','12')")
    repo.invalidate()
    assert repo.value("collector.interval_s") == 10 and repo.value("collector.history_days") == 12


# ---- service
def test_list_settings_shape():
    rows = service.list_settings(); r = {x["key"]: x for x in rows}
    assert len(rows) == len(SETTINGS)
    x = r["collector.interval_s"]
    assert (x["group"], x["type"], x["unit"], x["min"], x["max"], x["default"], x["value"], x["is_default"]) == ("Collector", "int", "s", 5, 3600, 10, 10, True)
    assert "jupiter.quote_assets" not in r and r["sched.jupiter.rps"]["default"] == 1.5 and r["dex.jupiter.quote_usd"]["default"] == 500 and not [k for k in r if k.startswith("jupiter.")]


def test_update_validates_everything_before_writing():
    service.update({"collector.interval_s": 20, "ui.live_ticks_max": 100})
    with pytest.raises(ValueError): service.update({"collector.interval_s": 30, "collector.history_days": 999})
    assert repo.value("collector.interval_s") == 20                           # the bad batch changed nothing
    with pytest.raises(LookupError, match="unknown setting"): service.update({"nope": 1})
    for bad in ({}, None, [1]):
        with pytest.raises(ValueError, match="non-empty object"): service.update(bad)
    rows = {x["key"]: x for x in service.update({"fee.default_dex_bps": 20})}
    assert rows["fee.default_dex_bps"]["value"] == 20 and rows["fee.default_dex_bps"]["is_default"] is False


def test_service_reset():
    service.update({"ui.live_ticks_max": 900})
    assert {x["key"]: x for x in service.reset("ui.live_ticks_max")}["ui.live_ticks_max"]["is_default"] is True
    with pytest.raises(LookupError): service.reset("nope")


# ---- API
def test_settings_api(client):
    s, rows = client.get("/api/settings"); assert s == 200 and len(rows) == len(SETTINGS)
    s, rows = client.patch("/api/settings", {"values": {"collector.interval_s": 25, "collector.enabled": True}})
    assert s == 200 and {x["key"]: x["value"] for x in rows}["collector.interval_s"] == 25
    assert client.get("/api/state")[1]["interval_s"] == 25
    assert client.patch("/api/settings", {"values": {"collector.interval_s": 1}})[0] == 400
    assert client.patch("/api/settings", {"values": {"nope": 1}})[0] == 404
    assert client.patch("/api/settings", {"values": {}})[0] == 400
    assert client.patch("/api/settings", {})[0] == 422                       # body without `values`
    s, rows = client.delete("/api/settings/collector.interval_s"); assert s == 200
    assert client.delete("/api/settings/zzz")[0] == 404
    assert client.get("/api/state")[1]["interval_s"] == 10
