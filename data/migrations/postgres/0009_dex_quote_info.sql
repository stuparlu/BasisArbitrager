-- BasisArbitrager PostgreSQL migration 0009 (plan docs/dex-arbitrage-plan.md step A4).
-- What a DEX quote says about itself, kept with the market's latest quote for the dashboard: which route filled it and how far the swap moved the price.
ALTER TABLE latest_quotes ADD COLUMN route TEXT;
ALTER TABLE latest_quotes ADD COLUMN impact_bps DOUBLE PRECISION;
