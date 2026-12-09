-- 0013: the live books ride the collector cycle now (docs/memory-plan.md): their cache TTL and entry cap are gone, so their
-- settings rows are removed. book.max_depth stays (the ceiling of a requested depth). Applied once; never edited afterwards.
DELETE FROM settings WHERE key IN ('book.ttl_orderbook_s', 'book.cache_entries');
