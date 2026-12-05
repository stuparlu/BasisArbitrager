-- BasisArbitrager PostgreSQL migration 0006: the equivalent of ../sqlite/0006_exchange_stream.sql (exchanges.stream_enabled, off by default).
ALTER TABLE exchanges ADD COLUMN stream_enabled INTEGER NOT NULL DEFAULT 0 CHECK(stream_enabled IN (0,1));
