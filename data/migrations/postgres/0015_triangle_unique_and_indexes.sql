-- 0015: the rules and keys the opportunity read model needs, in the database.
-- 1. ONE TRIANGLE PER USER AND SET OF THREE MARKETS. 0011 gave cross opportunities a uniqueness trigger but triangular had none,
--    and BATriangularService.add_watch validates markets, exchange and loop but not "already exists", so the same triangle could be
--    stored twice. The identity is the SET of markets: the tracker walks both ways from the start asset, so a rotated pick
--    (market_2 as market_1) is the same triangle.
-- 2. A KEY ON EVERY FOREIGN-KEY COLUMN that is not already the leading column of a unique key: cross_opportunities.pair_id (queried
--    by the delete-pair guard SELECT_CROSS_OPPORTUNITIES_BY_PAIR_COUNT) and triangular_opportunities.market_1_id/2_id/3_id (the
--    ON DELETE CASCADE targets, scanned whenever a market is deleted).
-- 3. pair_markets_identity has been NOT VALID since 0007, which kept a pre-0007 dex market (a mint in market_symbol, no token rows)
--    alive. New rows were always checked; this parses the rows that already exist — but only when every one of them satisfies it,
--    because one leftover pre-0007 row would make VALIDATE fail and the migration with it. A row that cannot satisfy it stays
--    switched off with the constraint still NOT VALID, and the notice names how many rows block it.
-- Applied once; never edited afterwards.

CREATE OR REPLACE FUNCTION trg_to_unique_triangle() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE u BIGINT; k BIGINT[];
BEGIN
  SELECT user_id INTO u FROM opportunities WHERE id = NEW.opportunity_id;
  k := ARRAY(SELECT x FROM unnest(ARRAY[NEW.market_1_id, NEW.market_2_id, NEW.market_3_id]) x ORDER BY x);
  IF EXISTS (
    SELECT 1 FROM triangular_opportunities t JOIN opportunities o ON o.id = t.opportunity_id
     WHERE o.user_id = u AND t.opportunity_id <> NEW.opportunity_id
       AND ARRAY(SELECT x FROM unnest(ARRAY[t.market_1_id, t.market_2_id, t.market_3_id]) x ORDER BY x) = k)
  THEN RAISE EXCEPTION 'one triangular opportunity per user and set of markets' USING ERRCODE = 'unique_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_to_unique_triangle BEFORE INSERT OR UPDATE ON triangular_opportunities FOR EACH ROW EXECUTE FUNCTION trg_to_unique_triangle();

CREATE INDEX ix_co_pair ON cross_opportunities(pair_id);
CREATE INDEX ix_to_market_1 ON triangular_opportunities(market_1_id);
CREATE INDEX ix_to_market_2 ON triangular_opportunities(market_2_id);
CREATE INDEX ix_to_market_3 ON triangular_opportunities(market_3_id);

DO $$
DECLARE bad BIGINT;
BEGIN
  SELECT COUNT(*) INTO bad FROM pair_markets m WHERE NOT (
       (m.market_type = 'dex' AND m.market_symbol IS NULL AND m.base_token_id IS NOT NULL AND m.quote_token_id IS NOT NULL AND m.base_token_id <> m.quote_token_id)
    OR (m.market_type <> 'dex' AND m.market_symbol IS NOT NULL AND m.base_token_id IS NULL AND m.quote_token_id IS NULL));
  IF bad > 0 THEN
    RAISE NOTICE 'pair_markets_identity stays NOT VALID: % market row(s) predate 0007 (a dex mint in market_symbol); delete and re-add them with their tokens', bad;
  ELSE
    ALTER TABLE pair_markets VALIDATE CONSTRAINT pair_markets_identity;
  END IF;
END $$;
