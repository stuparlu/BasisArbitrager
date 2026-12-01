-- trade-hydra SQLite migration 0004. The PostgreSQL twin lives in ../postgres/ and must stay equivalent.
-- Saved arbitrage reports. A report is a SNAPSHOT computed from quote_history (which is pruned) with the fees of the moment, so it
-- never changes afterwards and survives pruning. Labels are stored as text: deleting a pair/exchange/market later does not touch reports
-- (report_pairs.pair_id becomes NULL when its pair is deleted).
--   reports         one run: owner, name, period (unix ms), the net-gap threshold used, how many pairs/samples were examined
--   report_pairs    one row per pair that had at least one sample above the threshold: hits, max/avg net, first/last seen, time available
--   report_routes   per pair, each buy->sell route that went above the threshold (fees frozen)
--   report_windows  per pair, each continuous period the pair was above the threshold (the longest ones, capped by setting reports.max_windows)
PRAGMA foreign_keys = ON;

CREATE TABLE reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  period_from INTEGER NOT NULL,
  period_to INTEGER NOT NULL,
  min_net_bps REAL NOT NULL DEFAULT 0,
  pairs_checked INTEGER NOT NULL DEFAULT 0,
  samples INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL,
  CHECK(period_to >= period_from));
CREATE INDEX ix_reports_user ON reports(user_id);

CREATE TABLE report_pairs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  pair_id INTEGER REFERENCES pairs(id) ON DELETE SET NULL,
  pair TEXT NOT NULL,
  samples INTEGER NOT NULL CHECK(samples >= 0),
  hits INTEGER NOT NULL CHECK(hits > 0),
  max_net_bps REAL NOT NULL,
  avg_net_bps REAL NOT NULL,
  first_seen INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  available_s REAL NOT NULL CHECK(available_s >= 0),
  longest_s REAL NOT NULL CHECK(longest_s >= 0),
  windows INTEGER NOT NULL CHECK(windows > 0),
  best_route TEXT NOT NULL,
  UNIQUE(report_id, pair));
CREATE INDEX ix_report_pairs_pair ON report_pairs(pair_id);

CREATE TABLE report_routes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_pair_id INTEGER NOT NULL REFERENCES report_pairs(id) ON DELETE CASCADE,
  buy_label TEXT NOT NULL,
  sell_label TEXT NOT NULL,
  buy_fee_bps REAL NOT NULL,
  sell_fee_bps REAL NOT NULL,
  hits INTEGER NOT NULL CHECK(hits > 0),
  max_net_bps REAL NOT NULL,
  avg_net_bps REAL NOT NULL,
  first_seen INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  available_s REAL NOT NULL CHECK(available_s >= 0),
  longest_s REAL NOT NULL CHECK(longest_s >= 0),
  UNIQUE(report_pair_id, buy_label, sell_label));

CREATE TABLE report_windows(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_pair_id INTEGER NOT NULL REFERENCES report_pairs(id) ON DELETE CASCADE,
  start_ts INTEGER NOT NULL,
  end_ts INTEGER NOT NULL,
  duration_s REAL NOT NULL CHECK(duration_s >= 0),
  max_net_bps REAL NOT NULL,
  best_route TEXT NOT NULL,
  CHECK(end_ts >= start_ts));
CREATE INDEX ix_report_windows_pair ON report_windows(report_pair_id, start_ts);
