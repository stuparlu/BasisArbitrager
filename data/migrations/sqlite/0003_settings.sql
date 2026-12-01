-- trade-hydra SQLite migration 0003. The PostgreSQL twin lives in ../postgres/ and must stay equivalent.
-- settings: key/value pairs the admin can tweak (collector interval, UI polling, caches, default fees, Jupiter sizes, HTTP retries).
-- Only OVERRIDES are stored: a key without a row uses the default and the allowed range defined in backend/entity/setting.py.
-- value is text; the registry in code knows each key's type (int | float | list) and validates before writing.
CREATE TABLE settings(
  key TEXT PRIMARY KEY CHECK(length(key) > 0),
  value TEXT NOT NULL,
  updated_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER)*1000)) WITHOUT ROWID;
