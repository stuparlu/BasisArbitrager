-- trade-hydra PostgreSQL migration 0002: the equivalent of ../sqlite/0002_enums_mappings.sql.
-- 1. users.name -> users.username.
-- 2. Native ENUM types for exchanges.kind and pair_markets.market_type (SQLite keeps its CHECK(IN (...)) form).
-- 3. exchange_pair_mapping replaces pairs.supported_exchanges; 4. watchlist_exchanges replaces watchlist.exchange_ids.

ALTER TABLE users RENAME COLUMN name TO username;

CREATE TYPE exchange_kind AS ENUM ('cex','dex');
CREATE TYPE market_type AS ENUM ('spot','perp','dex');
ALTER TABLE exchanges DROP CONSTRAINT exchanges_kind_check;
ALTER TABLE exchanges ALTER COLUMN kind TYPE exchange_kind USING kind::exchange_kind;
ALTER TABLE pair_markets DROP CONSTRAINT pair_markets_market_type_check;
ALTER TABLE pair_markets ALTER COLUMN market_type TYPE market_type USING market_type::market_type;

CREATE TABLE exchange_pair_mapping(
  pair_id BIGINT NOT NULL REFERENCES pairs(id) ON DELETE CASCADE,
  exchange_id BIGINT NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  created_at BIGINT NOT NULL DEFAULT ((EXTRACT(EPOCH FROM clock_timestamp()) * 1000)::BIGINT),
  PRIMARY KEY(pair_id, exchange_id));
CREATE INDEX ix_epm_exchange ON exchange_pair_mapping(exchange_id);

CREATE UNIQUE INDEX uq_watchlist_id_pair ON watchlist(id, pair_id);
CREATE TABLE watchlist_exchanges(
  watchlist_id BIGINT NOT NULL,
  pair_id BIGINT NOT NULL,
  exchange_id BIGINT NOT NULL,
  PRIMARY KEY(watchlist_id, exchange_id),
  FOREIGN KEY(watchlist_id, pair_id) REFERENCES watchlist(id, pair_id) ON DELETE CASCADE,
  FOREIGN KEY(pair_id, exchange_id) REFERENCES exchange_pair_mapping(pair_id, exchange_id) ON DELETE CASCADE);
CREATE INDEX ix_wle_pair_exchange ON watchlist_exchanges(pair_id, exchange_id);

-- Copy the existing data out of the arrays.
INSERT INTO exchange_pair_mapping(pair_id, exchange_id) SELECT DISTINCT pair_id, exchange_id FROM pair_markets;
INSERT INTO watchlist_exchanges(watchlist_id, pair_id, exchange_id)
  SELECT w.id, w.pair_id, (j::text)::bigint FROM watchlist w, jsonb_array_elements(w.exchange_ids) j;

-- Retire the array triggers, functions and columns.
DROP TRIGGER trg_wl_ins ON watchlist;
DROP TRIGGER trg_wl_upd ON watchlist;
DROP TRIGGER trg_wl_exch_del ON exchanges;
DROP TRIGGER trg_wl_pm_del ON pair_markets;
DROP TRIGGER trg_wl_pm_upd ON pair_markets;
DROP FUNCTION trg_wl_check();
DROP FUNCTION trg_wl_exch_del();
DROP FUNCTION trg_wl_pm();
DROP FUNCTION wl_prune(BIGINT, BIGINT);
ALTER TABLE pairs DROP COLUMN supported_exchanges;
ALTER TABLE watchlist DROP COLUMN exchange_ids;

-- pair_markets keeps exchange_pair_mapping in sync (the triggers from 0001 stay, their bodies change).
-- Deleting a mapping row cascades to watchlist_exchanges.
CREATE OR REPLACE FUNCTION map_pair_exchange(pid BIGINT, eid BIGINT) RETURNS void LANGUAGE sql AS $$
  INSERT INTO exchange_pair_mapping(pair_id, exchange_id) VALUES (pid, eid) ON CONFLICT DO NOTHING;
$$;
CREATE OR REPLACE FUNCTION unmap_pair_exchange(pid BIGINT, eid BIGINT) RETURNS void LANGUAGE sql AS $$
  DELETE FROM exchange_pair_mapping WHERE pair_id = pid AND exchange_id = eid
    AND NOT EXISTS (SELECT 1 FROM pair_markets WHERE pair_id = pid AND exchange_id = eid);
$$;
CREATE OR REPLACE FUNCTION trg_pm_ins() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM map_pair_exchange(NEW.pair_id, NEW.exchange_id); RETURN NULL; END $$;
CREATE OR REPLACE FUNCTION trg_pm_del() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN PERFORM unmap_pair_exchange(OLD.pair_id, OLD.exchange_id); RETURN NULL; END $$;
CREATE OR REPLACE FUNCTION trg_pm_upd() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM map_pair_exchange(NEW.pair_id, NEW.exchange_id);
  PERFORM unmap_pair_exchange(OLD.pair_id, OLD.exchange_id);
  RETURN NULL;
END $$;
DROP FUNCTION refresh_pair_exchanges(BIGINT);

-- A watchlist row left without exchanges is deleted (the old CHECK demanded a non-empty array). An empty row can exist only
-- between the INSERT of the watchlist row and its first watchlist_exchanges row inside the same transaction.
CREATE OR REPLACE FUNCTION trg_wle_del() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM watchlist WHERE id = OLD.watchlist_id AND NOT EXISTS (SELECT 1 FROM watchlist_exchanges WHERE watchlist_id = OLD.watchlist_id);
  RETURN NULL;
END $$;
CREATE TRIGGER trg_wle_del AFTER DELETE ON watchlist_exchanges FOR EACH ROW EXECUTE FUNCTION trg_wle_del();
