-- 0014: a triangular opportunity is three markets of ONE exchange, whatever their market type (spot, perp or dex) — the market type
-- plays no role. The loop is checked on the same asset identity the engine uses (evaluation.market_assets): a token address for a dex
-- market (`chain:address` of its token row), the pair's symbol otherwise.
-- Replaces trg_to_markets from 0011, which demanded spot markets and compared pair symbols only. Applied once; never edited afterwards.
CREATE OR REPLACE FUNCTION trg_to_markets() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE bad BIGINT; assets TEXT[];
BEGIN
  SELECT id INTO bad FROM pair_markets
   WHERE id IN (NEW.market_1_id, NEW.market_2_id, NEW.market_3_id) AND exchange_id <> NEW.exchange_id LIMIT 1;
  IF bad IS NOT NULL THEN RAISE EXCEPTION 'market % is not a market of exchange %', bad, NEW.exchange_id USING ERRCODE = 'check_violation'; END IF;
  SELECT array_agg(x) INTO assets FROM (
    SELECT CASE WHEN m.base_token_id IS NOT NULL AND bt.address IS NOT NULL THEN e.chain || ':' || bt.address ELSE p.base_symbol END AS x
      FROM pair_markets m JOIN pairs p ON p.id = m.pair_id JOIN exchanges e ON e.id = m.exchange_id
      LEFT JOIN tokens bt ON bt.id = m.base_token_id
     WHERE m.id IN (NEW.market_1_id, NEW.market_2_id, NEW.market_3_id)
    UNION ALL
    SELECT CASE WHEN m.quote_token_id IS NOT NULL AND qt.address IS NOT NULL THEN e.chain || ':' || qt.address ELSE p.quote_symbol END
      FROM pair_markets m JOIN pairs p ON p.id = m.pair_id JOIN exchanges e ON e.id = m.exchange_id
      LEFT JOIN tokens qt ON qt.id = m.quote_token_id
     WHERE m.id IN (NEW.market_1_id, NEW.market_2_id, NEW.market_3_id)) s;
  IF (SELECT COUNT(DISTINCT x) FROM unnest(assets) x) <> 3
     OR EXISTS (SELECT 1 FROM unnest(assets) x GROUP BY x HAVING COUNT(*) <> 2) THEN
    RAISE EXCEPTION 'the three markets do not form one closed loop of three assets' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
