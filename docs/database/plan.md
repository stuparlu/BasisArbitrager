# Database plan — opportunities, triangular, event log (state at 0.22.5)

One plan per layer: this file (database), `docs/backend/plan.md`, `docs/frontend/plan.md`; the matching diagram is
`docs/database/diagrams/database.mmd` (tables), `triggers.mmd`, `types.mmd`, `migrations.mmd`.

**Status:** the schema work of steps 8–10 is built, applied and covered by the backend suite (17 migrations, `0001`–`0017`,
applied on start-up by `BADatabaseMigration`). `0015` closed the two gaps the opportunity read model left: triangular
uniqueness and the missing keys on the child tables' foreign-key columns. `0016` adds the triangular report tables and moves
the report threshold from `reports` to each stored result row (`min_net_bps` on `report_pairs` and `report_triangles`).
`0017` adds the notification layer: `notifiers`, `notifier_config` and `user_notifiers`.
Nothing in this layer is open; new needs come as a new numbered migration.

## 1. Decisions that bind this layer

1. **`watchlist` is `opportunities`** with a `type` column (`cross` | `triangular`, an enum like `exchange_kind` and
   `market_type`, so a new type is one migration). Each type has its own child table. Existing watches migrated as cross.
2. **A triangular opportunity is exactly three markets on ONE exchange, any market type**, chosen by the user. There is no
   `start_asset` column: the start asset is the quote asset of market 1, and the loop is walked both ways from it.
3. **Asset identity in the trigger** is the same one the engine uses (`evaluation.market_assets`): the token address
   (`chain:address` of the market's token row) when the market has one, the pair's symbol otherwise. `0014` replaced the
   spot-only rule of `0011`; the same-exchange check stayed.
4. **`user_id` lives only on `opportunities`**, never on the child tables — so "one cross watch per user and pair" is a
   trigger on `cross_opportunities` that reads the owner from the base row.
5. **Events:** one row per event; an event ends at the first cycle below the threshold, and a gap that dips below and
   returns is two separate events.
6. **No `opportunity_markets` table:** each type answers `markets()` from its own tables (cross: `pair_markets` joined with
   `cross_opportunity_exchanges`; triangular: its three market columns).
7. **A triangle is unique per user and set of three markets** (`trg_to_unique_triangle`, `0015`). The SET is the identity,
   because the tracker walks both ways from the start asset, so a rotated pick (`market_2` stored as `market_1`) is the same
   triangle. Cross mirrors it with `trg_co_unique_pair`; both raise `unique_violation`, which the API answers as a 400.
8. **The event log keeps the quote retention:** `collector.history_days` prunes `opportunity_events` whose `ended_at` is older
   than the window (an open event, `ended_at NULL`, is never touched), in the same cycle and on the same interval
   (`collector.prune_every_s`) as `quote_history` — the event log gets no setting of its own.

## 2. Conventions

Ids are `BIGINT` identity, times are unix milliseconds in `BIGINT`, flags are `INTEGER` 0/1, bps and prices are
`DOUBLE PRECISION`. Every foreign-key column carries an index unless it already leads a unique key or the primary key
(`0015` added the four the opportunity children were missing: `cross_opportunities.pair_id`, `triangular_opportunities.
market_1_id/2_id/3_id` — the `ON DELETE CASCADE` targets, scanned on every market delete). An applied migration is never
edited; every change is a new file in `data/migrations/postgres/` and is checked on a scratch PostgreSQL first.

## 3. Tables this plan touches

**opportunities** — the unit the user watches

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| type | ENUM(cross, triangular) | NOT NULL |  |
| min_net_bps | DOUBLE PRECISION | NOT NULL | was `min_gap_bps`; the API still sends `min_gap_bps` |
| enabled | INTEGER | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |

**cross_opportunities** — `opportunity_id` PK/FK opportunities cascade, `pair_id` FK pairs cascade.

**cross_opportunity_exchanges** — PK(opportunity_id, exchange_id); one row per exchange compared; same shape as the old
`watchlist_exchanges`.

**triangular_opportunities** — `opportunity_id` PK/FK cascade, `exchange_id` FK exchanges, `market_1_id`/`market_2_id`/
`market_3_id` FK `pair_markets` cascade. Market 1 defines the start asset (its quote asset).

**opportunity_events** — one row per event

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| opportunity_id | BIGINT | NULL | FK opportunities, SET NULL (the event outlives the opportunity) |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| type | ENUM(cross, triangular) | NOT NULL |  |
| label | TEXT | NOT NULL | e.g. `USDT → BTC → ETH → USDT`, `buy bybit → sell binance` |
| started_at | BIGINT | NOT NULL |  |
| last_seen_at | BIGINT | NOT NULL |  |
| ended_at | BIGINT | NULL | NULL while it lasts |
| net_bps_start · net_bps_max | DOUBLE PRECISION | NOT NULL |  |
| size · size_asset | DOUBLE PRECISION · TEXT | NULL | executable size and its asset |
| legs · fees_bps | TEXT | NOT NULL | JSON text, read back only, never queried |
| seen | INTEGER | NOT NULL | 0 counts in the unread badge |

**reports** (0004, changed by 0016) — one saved snapshot per run: `id`, `user_id` (FK users cascade), `name`, `period_from`,
`period_to`, `pairs_checked`, `triangles_checked` (0016), `samples`, `created_at`. No threshold column since 0016: each
result row freezes the level it was scanned at. `report_pairs` gained `min_net_bps` (0016, backfilled from the old
`reports.min_net_bps`).

**report_triangles** (0016) — one row per triangular opportunity with at least one direction above its level: `id`, `report_id`
(FK reports cascade), `opportunity_id` (nullable FK opportunities SET NULL), `exchange`, `leg_1..leg_3` (market labels,
picked order), `min_net_bps`, `samples`, `hits`, `max_net_bps`, `avg_net_bps`, `first_seen`, `last_seen`, `available_s`,
`longest_s`, `windows`, `best_route` (direction path). **report_triangle_routes** — one row per loop direction with hits:
`report_triangle_id` (FK cascade), `path`, `leg_1..3_label/side/fee_bps`, `hits`, `max/avg_net_bps`, `first_seen`,
`last_seen`, `available_s`, `longest_s`, `UNIQUE(report_triangle_id, path)`. **report_triangle_windows** — one row per
availability window: `report_triangle_id`, `start_ts`, `end_ts`, `duration_s`, `max_net_bps`, `best_route`.

**notifiers** (0017) — one admin-added notification target

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| name | TEXT | NOT NULL | UNIQUE |
| service | TEXT | NOT NULL | the handler's service name (`email`); no CHECK list — the valid names come from `engine/notifier.HANDLERS`, so a new service needs no migration |
| enabled | INTEGER | NOT NULL | default 1, CHECK 0/1 |
| created_at | BIGINT | NOT NULL |  |

**notifier_config** (0017) — one plain key/value row per service config key (`host`, `port`, `security`, `username`,
`password`, `from` for email): PK(notifier_id, config_key), `notifier_id` FK notifiers cascade, `config_value` TEXT (may be
`''`), `created_at` = when the key was first set. The transport only: the recipient is not here.

**user_notifiers** (0017) — the addresses a user added in their own settings: `id`, `user_id` FK users cascade, `notifier_id`
FK notifiers cascade, `address` (the target the user typed: an e-mail address now), `created_at`, UNIQUE(user_id,
notifier_id, address); deleting a notifier drops its config rows and the users' entries on it, deleting a user drops their
entries. Several rows per user and notifier are allowed (two addresses → the digest goes to both).

Unchanged and reused: `pairs`, `exchanges` (`stream_enabled` dropped by `0012`), `pair_markets` (the market: `pair_id` +
`exchange_id` + `market_type` + optional token ids, unique on the three), `exchange_pair_mapping` (kept by trigger while a
pair has a market on the exchange), `latest_quotes` (PK `pair_market_id`, DEX `route`/`impact_bps`), `quote_history`
(PK `pair_market_id, ts`), plus `users`, `user_auth`, `sessions`, `login_attempts`, `accounts`, `exchange_credentials`,
`tokens`, `settings`, `report_routes`, `report_windows`, `schema_migrations`.

## 4. Triggers

- `exchange_pair_mapping` is filled/removed by triggers while a pair has a market on that exchange.
- A cross opportunity compares only exchanges that have a market for its pair.
- A triangular opportunity: the three markets belong to its `exchange_id`, are three different markets, and form one closed
  loop of three assets (each asset exactly twice) — checked on token address / symbol, never on market type (`0014`).
- One cross opportunity per user and pair (reads the owner from `opportunities`); one triangular opportunity per user and
  set of three markets (`trg_to_unique_triangle`, `0015`, reads the owner the same way).
- `pair_markets_identity` was `NOT VALID` from `0007` on (it kept a pre-0007 dex market alive); `0015` validates it when
  every row satisfies it and otherwise leaves it `NOT VALID` with a notice naming how many rows block it.

## 5. Migrations (history, one line each)

| file | what |
| --- | --- |
| 0001_initial | users, user_auth, sessions, exchanges, accounts, pairs, pair_markets, watchlist, latest_quotes, quote_history, settings, reports |
| 0002_enums_mappings | `exchange_pair_mapping` + `pair_markets` triggers, watchlist shape |
| 0003_settings · 0004_reports · 0005_auth | settings defaults · report_* tables · `login_attempts`, `must_change_password` |
| 0006_exchange_stream | `exchanges.stream_enabled` (dropped again by `0012`) |
| 0007_tokens · 0008_dex_settings · 0009_dex_quote_info | `tokens` + token FKs + chain trigger · DEX settings · quote `route`/`impact_bps` |
| 0010_triangle_watches | `triangle_watches` (replaced by `0011`) |
| 0011_opportunities | `opportunities` + cross/triangular children + `opportunity_events`; copies watches (ids kept), drops `watchlist`, `watchlist_exchanges`, `triangle_watches` |
| 0012_drop_exchange_stream | drops `exchanges.stream_enabled` and the `feed.*` settings; the backup loader now intersects a file's columns with `information_schema.columns`, so older backups still load |
| 0013_drop_book_cache_settings | deletes `book.ttl_orderbook_s` and `book.cache_entries` (books ride the monitoring cycle) |
| 0014_triangle_any_market_type | replaces `trg_to_markets`: same-exchange check kept, spot rule dropped, loop checked on `chain:address` for a dex leg / symbol otherwise |
| 0015_triangle_unique_and_indexes | `trg_to_unique_triangle` (one triangle per user and set of markets), indexes on `cross_opportunities.pair_id` and `triangular_opportunities.market_1/2/3_id`, `pair_markets_identity` validated when no pre-0007 row blocks it |
| 0016_report_triangles | `report_triangles`, `report_triangle_routes`, `report_triangle_windows`; `report_pairs.min_net_bps` (backfilled), `reports.min_net_bps` dropped, `reports.triangles_checked` added |
| 0017_notifiers | `notifiers`, `notifier_config`, `user_notifiers` (admin notification targets, their per-service config key/value rows, the users' own addresses) |

## 6. Settled points

- The `triangle_watches` rows held no explicit markets, so they could not be carried over as triangles — the price of
  dropping `start_asset`; the table was dropped with `0011`.
- Texts inside SQL files stay as they are; constraint and trigger errors are mapped by constraint name to an error key in
  the backend, and that key must also exist in `frontend/js/strings.js`.
- Every button that writes goes through a coded error (`BAAppErrors.<key>`), never a literal.

## 7. Rules that stay

- Schema changes go into a new numbered file in `data/migrations/postgres/`; an applied migration is never edited.
- A new migration is checked on a scratch PostgreSQL first (accept/reject cases on the real triggers).
- Everything runs in containers; the real stack is touched only when he says so.
