-- trade-hydra SQLite migration 0002. The PostgreSQL twin lives in ../postgres/ and must stay equivalent.
-- 1. users.name -> users.username.
-- 2. Enums: SQLite has no enum type; exchanges.kind ('cex','dex') and pair_markets.market_type ('spot','perp','dex') keep their
--    CHECK(... IN (...)) from 0001, which is the SQLite form of an enum. PostgreSQL gets native ENUM types in its 0002.
-- 3. exchange_pair_mapping(pair_id, exchange_id) replaces the JSON array pairs.supported_exchanges. One row per (pair, exchange)
--    is the PRIMARY KEY, so a pair-to-exchange link exists at most once. Kept in sync from pair_markets by triggers (do not edit by hand).
-- 4. watchlist_exchanges(watchlist_id, pair_id, exchange_id) replaces the JSON array watchlist.exchange_ids. The composite FK to
--    exchange_pair_mapping means a watchlist can only name exchanges where the pair has a market; FK cascades replace the old array triggers.
PRAGMA foreign_keys = ON;

ALTER TABLE users RENAME COLUMN name TO username;

CREATE TABLE exchange_pair_mapping(
  pair_id INTEGER NOT NULL REFERENCES pairs(id) ON DELETE CASCADE,
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER)*1000),
  PRIMARY KEY(pair_id, exchange_id)) WITHOUT ROWID;
CREATE INDEX ix_epm_exchange ON exchange_pair_mapping(exchange_id);

CREATE UNIQUE INDEX uq_watchlist_id_pair ON watchlist(id, pair_id);
CREATE TABLE watchlist_exchanges(
  watchlist_id INTEGER NOT NULL,
  pair_id INTEGER NOT NULL,
  exchange_id INTEGER NOT NULL,
  PRIMARY KEY(watchlist_id, exchange_id),
  FOREIGN KEY(watchlist_id, pair_id) REFERENCES watchlist(id, pair_id) ON DELETE CASCADE,
  FOREIGN KEY(pair_id, exchange_id) REFERENCES exchange_pair_mapping(pair_id, exchange_id) ON DELETE CASCADE) WITHOUT ROWID;
CREATE INDEX ix_wle_pair_exchange ON watchlist_exchanges(pair_id, exchange_id);

-- Copy the existing data out of the arrays.
INSERT INTO exchange_pair_mapping(pair_id, exchange_id) SELECT DISTINCT pair_id, exchange_id FROM pair_markets;
INSERT INTO watchlist_exchanges(watchlist_id, pair_id, exchange_id)
  SELECT w.id, w.pair_id, j.value FROM watchlist w, json_each(w.exchange_ids) j;

-- Retire the array triggers and columns.
DROP TRIGGER trg_pm_ins;
DROP TRIGGER trg_pm_del;
DROP TRIGGER trg_pm_upd;
DROP TRIGGER trg_wl_ins;
DROP TRIGGER trg_wl_upd;
DROP TRIGGER trg_wl_exch_del;
DROP TRIGGER trg_wl_pm_del;
DROP TRIGGER trg_wl_pm_upd;
ALTER TABLE pairs DROP COLUMN supported_exchanges;
ALTER TABLE watchlist DROP COLUMN exchange_ids;

-- pair_markets keeps exchange_pair_mapping in sync: a mapping row exists while the pair has at least one market on the exchange
-- (spot and perp count together). Deleting the mapping row cascades to watchlist_exchanges.
CREATE TRIGGER trg_pm_ins AFTER INSERT ON pair_markets BEGIN
  INSERT OR IGNORE INTO exchange_pair_mapping(pair_id, exchange_id) VALUES(NEW.pair_id, NEW.exchange_id);
END;
CREATE TRIGGER trg_pm_del AFTER DELETE ON pair_markets BEGIN
  DELETE FROM exchange_pair_mapping WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id
    AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
END;
CREATE TRIGGER trg_pm_upd AFTER UPDATE OF pair_id, exchange_id ON pair_markets BEGIN
  INSERT OR IGNORE INTO exchange_pair_mapping(pair_id, exchange_id) VALUES(NEW.pair_id, NEW.exchange_id);
  DELETE FROM exchange_pair_mapping WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id
    AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
END;

-- A watchlist row left without exchanges is deleted (the old CHECK demanded a non-empty array). An empty row can exist only
-- between the INSERT of the watchlist row and its first watchlist_exchanges row inside the same transaction.
CREATE TRIGGER trg_wle_del AFTER DELETE ON watchlist_exchanges BEGIN
  DELETE FROM watchlist WHERE id=OLD.watchlist_id AND NOT EXISTS (SELECT 1 FROM watchlist_exchanges WHERE watchlist_id=OLD.watchlist_id);
END;
