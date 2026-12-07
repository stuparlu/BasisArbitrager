-- BasisArbitrager PostgreSQL migration 0008 (plan docs/dex-arbitrage-plan.md step A3).
-- The Jupiter settings become the per-DEX family dex.<exchange>.*; the ladder (and its cache and slippage settings) is gone: the live view of a DEX
-- market shows the latest stored quote. Only overrides exist in this table, so this renames the ones that were set and drops the removed ones.
UPDATE settings SET key = 'dex.jupiter.' || substr(key, 9) WHERE key IN ('jupiter.quote_usd', 'jupiter.validate_usd', 'jupiter.max_attempts', 'jupiter.retry_backoff_s');
DELETE FROM settings WHERE key IN ('jupiter.ladder_usd', 'jupiter.ladder_pause_s', 'jupiter.slippage_bps', 'book.ttl_quotes_s');
