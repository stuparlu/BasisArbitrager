-- trade-hydra SQLite schema, migration 0001. Applied once by the backend at start (or: python -m backend.db.migrate),
-- recorded in schema_migrations. An applied migration is never edited: further changes go in 0002_*.sql, 0003_*.sql, ...
-- The PostgreSQL twin lives in ../postgres/ and must stay equivalent.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  created_at INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS exchanges(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL CHECK(kind IN ('cex','dex')),
  api_base TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS accounts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  label TEXT NOT NULL,
  is_demo INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL,
  UNIQUE(user_id, exchange_id, label));
CREATE UNIQUE INDEX IF NOT EXISTS uq_accounts_id_exchange ON accounts(id, exchange_id);

-- One row per credential: e.g. (account 1, exchange 2, 'api_key', '<value>'). Values are plain text.
CREATE TABLE IF NOT EXISTS exchange_credentials(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  exchange_id INTEGER NOT NULL,
  credential_key TEXT NOT NULL,
  credential_value TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE(account_id, credential_key),
  FOREIGN KEY(account_id, exchange_id) REFERENCES accounts(id, exchange_id) ON DELETE CASCADE,
  FOREIGN KEY(exchange_id) REFERENCES exchanges(id) ON DELETE CASCADE);

-- Two assets paired up, e.g. BTC priced in USDC. Pairs are not monitored themselves; users put them on a watchlist.
-- supported_exchanges: JSON array of exchange ids (SQLite has no array type, e.g. [1,2]).
-- Kept in sync from pair_markets by the triggers below: do not edit by hand.
CREATE TABLE IF NOT EXISTS pairs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  base_symbol TEXT NOT NULL,
  quote_symbol TEXT NOT NULL,
  supported_exchanges TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(supported_exchanges) AND json_type(supported_exchanges)='array'),
  created_at INTEGER NOT NULL,
  CHECK(base_symbol <> quote_symbol),
  UNIQUE(base_symbol, quote_symbol));

-- Where a pair trades and what that market is called there:
-- ticker on a CEX ('BTCUSDC' spot, 'BTCPERP' perp) or the token address on a DEX.
-- fee_taker_bps: taker fee in basis points, used for the net gap. enabled=0 pauses the market.
CREATE TABLE IF NOT EXISTS pair_markets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pair_id INTEGER NOT NULL REFERENCES pairs(id) ON DELETE CASCADE,
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  market_type TEXT NOT NULL CHECK(market_type IN ('spot','perp','dex')),
  market_symbol TEXT NOT NULL,
  fee_taker_bps REAL NOT NULL DEFAULT 0 CHECK(fee_taker_bps >= 0),
  enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER)*1000),
  UNIQUE(pair_id, exchange_id, market_type));

-- Latest price of each market: ONE row per market, overwritten on every fetch (no history, never grows).
-- A DEX may only have price; a CEX has bid/ask too. fetched_at is unix ms.
CREATE TABLE IF NOT EXISTS latest_quotes(
  pair_market_id INTEGER PRIMARY KEY REFERENCES pair_markets(id) ON DELETE CASCADE,
  bid REAL, ask REAL, price REAL,
  bid_depth REAL CHECK(bid_depth IS NULL OR bid_depth >= 0),     -- coins (base asset) available at the best bid
  ask_depth REAL CHECK(ask_depth IS NULL OR ask_depth >= 0),     -- coins (base asset) available at the best ask
  fetched_at INTEGER NOT NULL,
  CHECK(bid IS NULL OR ask IS NULL OR bid <= ask),
  CHECK(bid IS NOT NULL OR ask IS NOT NULL OR price IS NOT NULL));

CREATE TRIGGER IF NOT EXISTS trg_pm_touch AFTER UPDATE ON pair_markets WHEN NEW.updated_at = OLD.updated_at BEGIN
  UPDATE pair_markets SET updated_at = (CAST(strftime('%s','now') AS INTEGER)*1000) WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_pm_ins AFTER INSERT ON pair_markets BEGIN
  UPDATE pairs SET supported_exchanges=(SELECT json_group_array(exchange_id) FROM (SELECT DISTINCT exchange_id FROM pair_markets WHERE pair_id=NEW.pair_id ORDER BY exchange_id)) WHERE id=NEW.pair_id;
END;
CREATE TRIGGER IF NOT EXISTS trg_pm_del AFTER DELETE ON pair_markets BEGIN
  UPDATE pairs SET supported_exchanges=(SELECT json_group_array(exchange_id) FROM (SELECT DISTINCT exchange_id FROM pair_markets WHERE pair_id=OLD.pair_id ORDER BY exchange_id)) WHERE id=OLD.pair_id;
END;
CREATE TRIGGER IF NOT EXISTS trg_pm_upd AFTER UPDATE OF pair_id, exchange_id ON pair_markets BEGIN
  UPDATE pairs SET supported_exchanges=(SELECT json_group_array(exchange_id) FROM (SELECT DISTINCT exchange_id FROM pair_markets WHERE pair_id=OLD.pair_id ORDER BY exchange_id)) WHERE id=OLD.pair_id;
  UPDATE pairs SET supported_exchanges=(SELECT json_group_array(exchange_id) FROM (SELECT DISTINCT exchange_id FROM pair_markets WHERE pair_id=NEW.pair_id ORDER BY exchange_id)) WHERE id=NEW.pair_id;
END;

-- What a user watches: one row per (user, pair). exchange_ids is a JSON array of exchange ids, e.g. [1,2].
-- enabled=1 means "actively watched": only enabled rows should be watched.
-- min_gap_bps: the app only shows/alerts a gap at or above this many basis points.
CREATE TABLE IF NOT EXISTS watchlist(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  pair_id INTEGER NOT NULL REFERENCES pairs(id) ON DELETE CASCADE,
  exchange_ids TEXT NOT NULL CHECK(json_valid(exchange_ids) AND json_type(exchange_ids)='array' AND json_array_length(exchange_ids)>0),
  min_gap_bps REAL NOT NULL DEFAULT 0 CHECK(min_gap_bps >= 0),
  enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
  created_at INTEGER NOT NULL,
  UNIQUE(user_id, pair_id));

-- Every id in the array must be an integer and an exchange where the pair has a market.
CREATE TRIGGER IF NOT EXISTS trg_wl_ins BEFORE INSERT ON watchlist
WHEN EXISTS (SELECT 1 FROM json_each(NEW.exchange_ids) j WHERE j.type<>'integer' OR j.value NOT IN (SELECT exchange_id FROM pair_markets WHERE pair_id=NEW.pair_id)) BEGIN
  SELECT RAISE(ABORT, 'exchange_ids must be exchanges where the pair has a market');
END;
CREATE TRIGGER IF NOT EXISTS trg_wl_upd BEFORE UPDATE OF pair_id, exchange_ids ON watchlist
WHEN EXISTS (SELECT 1 FROM json_each(NEW.exchange_ids) j WHERE j.type<>'integer' OR j.value NOT IN (SELECT exchange_id FROM pair_markets WHERE pair_id=NEW.pair_id)) BEGIN
  SELECT RAISE(ABORT, 'exchange_ids must be exchanges where the pair has a market');
END;

-- Arrays cannot cascade, so when an exchange is deleted remove it from every watchlist array (and drop rows left empty).
CREATE TRIGGER IF NOT EXISTS trg_wl_exch_del AFTER DELETE ON exchanges BEGIN
  UPDATE watchlist SET exchange_ids=(SELECT COALESCE(json_group_array(value),'[]') FROM json_each(exchange_ids) WHERE value<>OLD.id)
    WHERE EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.id) AND json_array_length(exchange_ids)>1;
  DELETE FROM watchlist WHERE EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.id) AND json_array_length(exchange_ids)=1;
END;

-- When a pair loses its LAST market on an exchange (spot and perp count separately), remove that exchange from the watchlist arrays
-- for the pair, and delete watchlist rows left empty.
CREATE TRIGGER IF NOT EXISTS trg_wl_pm_del AFTER DELETE ON pair_markets BEGIN
  UPDATE watchlist SET exchange_ids=(SELECT json_group_array(value) FROM json_each(exchange_ids) WHERE value<>OLD.exchange_id)
    WHERE pair_id=OLD.pair_id AND json_array_length(exchange_ids)>1 AND EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.exchange_id)
      AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
  DELETE FROM watchlist
    WHERE pair_id=OLD.pair_id AND json_array_length(exchange_ids)=1 AND EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.exchange_id)
      AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
END;
CREATE TRIGGER IF NOT EXISTS trg_wl_pm_upd AFTER UPDATE OF pair_id, exchange_id ON pair_markets BEGIN
  UPDATE watchlist SET exchange_ids=(SELECT json_group_array(value) FROM json_each(exchange_ids) WHERE value<>OLD.exchange_id)
    WHERE pair_id=OLD.pair_id AND json_array_length(exchange_ids)>1 AND EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.exchange_id)
      AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
  DELETE FROM watchlist
    WHERE pair_id=OLD.pair_id AND json_array_length(exchange_ids)=1 AND EXISTS (SELECT 1 FROM json_each(exchange_ids) WHERE value=OLD.exchange_id)
      AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id=OLD.pair_id AND exchange_id=OLD.exchange_id);
END;

-- Indexes on foreign key columns (the leading column of a UNIQUE constraint is already indexed, so those are skipped).
CREATE INDEX IF NOT EXISTS ix_accounts_user ON accounts(user_id);
CREATE INDEX IF NOT EXISTS ix_accounts_exchange ON accounts(exchange_id);
CREATE INDEX IF NOT EXISTS ix_credentials_exchange ON exchange_credentials(exchange_id);
CREATE INDEX IF NOT EXISTS ix_pair_markets_exchange ON pair_markets(exchange_id);
CREATE INDEX IF NOT EXISTS ix_watchlist_pair ON watchlist(pair_id);

-- Price history: one row per market per collector cycle (all markets of a cycle share the same ts, unix ms).
-- Pruned by the collector to the last N days (default 7), so the table stays bounded. Net gaps are NOT stored:
-- they are computed at read time from these quotes and the current fees.
CREATE TABLE IF NOT EXISTS quote_history(
  pair_market_id INTEGER NOT NULL REFERENCES pair_markets(id) ON DELETE CASCADE,
  ts INTEGER NOT NULL,
  bid REAL, ask REAL, price REAL,
  bid_depth REAL CHECK(bid_depth IS NULL OR bid_depth >= 0),
  ask_depth REAL CHECK(ask_depth IS NULL OR ask_depth >= 0),
  PRIMARY KEY(pair_market_id, ts),
  CHECK(bid IS NULL OR ask IS NULL OR bid <= ask),
  CHECK(bid IS NOT NULL OR ask IS NOT NULL OR price IS NOT NULL)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_quote_history_ts ON quote_history(ts);
