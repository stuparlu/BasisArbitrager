-- BasisArbitrager PostgreSQL migration 0003 (override-only key/value settings).
CREATE TABLE settings(
  key TEXT PRIMARY KEY CHECK(length(key) > 0),
  value TEXT NOT NULL,
  updated_at BIGINT NOT NULL DEFAULT ((EXTRACT(EPOCH FROM clock_timestamp()) * 1000)::BIGINT));
