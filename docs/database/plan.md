# Database plan — opportunities, triangular arbitrage, event log

Split into one plan per area: `docs/backend/plan.md`, `docs/frontend/plan.md`, `docs/database/plan.md`
(the matching diagram is `docs/database/diagrams/database.mmd`). This file owns the schema work.

Status: PLAN AGREED. Steps 8-10 SCHEMA DONE: `0011_opportunities.sql` creates opportunities + cross/triangular children
and `opportunity_events`, copies existing watches (ids kept) and drops the old tables; applied and its triggers checked on
a scratch postgres. Event capture/API/UI done in code; test updates remain.
Wording: "circular" and "triangular" are the same thing; the UI and the code say **Triangular**.
Read-only: no order placement.

## 1. Decisions that bind this layer

1. **Database:** `watchlist` is renamed `opportunities` with a `type` column (`cross` or `triangular`); existing
   watches migrate as cross-exchange; each type has its own child table (structure below).
2. **Triangular opportunity** = a set of pairs on ONE exchange; both directions of every closed loop are tried. One
   triangle is exactly three markets on that exchange, chosen by the user, never auto-created. There is no
   `start_asset` column: the start asset is the QUOTE asset of market 1.
3. **Events:** one row per event; an event ends at the first cycle below the threshold; a gap that dips below the
   threshold and returns is two separate events. `user_id` exists only on `opportunities`, never on the child tables.
4. Earlier rules that stay: no parallel pipelines (reuse collector, feeds, board, history); no auto-created leg pairs;
   detected events must be stored (event log, step 10).

## 2. What exists today (read from the running database, 8 Dec, schema version 0010)

Conventions: ids are BIGINT identity, times are unix milliseconds in BIGINT, flags are INTEGER 0/1, bps and prices are
DOUBLE PRECISION. "Null" = NOT NULL or nullable.

This plan touches `pairs`, `exchanges`, `pair_markets`, `exchange_pair_mapping`, `watchlist`, `watchlist_exchanges`,
`triangle_watches`, `latest_quotes`, `quote_history`. Unchanged: `reports`, `report_pairs`, `report_routes`,
`report_windows` (snapshots with text labels), `users`, `user_auth`, `sessions`, `login_attempts`, `accounts`,
`exchange_credentials`, `tokens`, `settings`, `schema_migrations`.

### Today, the tables this plan touches

**pairs** UNIQUE(base_symbol, quote_symbol)

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| base_symbol | TEXT | NOT NULL |  |
| quote_symbol | TEXT | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |

**exchanges** (`kind` is the exchange kind, unrelated to the opportunity `type`)

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| name | TEXT | NOT NULL | unique |
| kind | ENUM(cex, dex) | NOT NULL |  |
| api_base | TEXT | NOT NULL |  |
| enabled | INTEGER | NOT NULL |  |
| stream_enabled | INTEGER | NOT NULL |  |
| chain | TEXT | NULL | set exactly when kind = dex |
| created_at | BIGINT | NOT NULL |  |

**pair_markets (the "market")** UNIQUE(pair_id, exchange_id, market_type)

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| pair_id | BIGINT | NOT NULL | FK pairs, cascade |
| exchange_id | BIGINT | NOT NULL | FK exchanges, cascade |
| market_type | ENUM(spot, perp, dex) | NOT NULL |  |
| market_symbol | TEXT | NULL | NULL for dex |
| base_token_id | BIGINT | NULL | FK tokens, cascade; dex only |
| quote_token_id | BIGINT | NULL | FK tokens, cascade; dex only |
| fee_taker_bps | DOUBLE PRECISION | NOT NULL |  |
| enabled | INTEGER | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |
| updated_at | BIGINT | NOT NULL |  |

**exchange_pair_mapping** PK(pair_id, exchange_id); filled by triggers while the pair has a market there

| Column | Type | Null | Notes |
|---|---|---|---|
| pair_id | BIGINT | NOT NULL | FK pairs, cascade |
| exchange_id | BIGINT | NOT NULL | FK exchanges, cascade |
| created_at | BIGINT | NOT NULL |  |

**watchlist** UNIQUE(user_id, pair_id); UNIQUE(id, pair_id)

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| pair_id | BIGINT | NOT NULL | FK pairs, cascade |
| min_gap_bps | DOUBLE PRECISION | NOT NULL | >= 0 |
| enabled | INTEGER | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |

**watchlist_exchanges** PK(watchlist_id, exchange_id); FK (watchlist_id, pair_id) to watchlist; FK (pair_id,
exchange_id) to exchange_pair_mapping

| Column | Type | Null | Notes |
|---|---|---|---|
| watchlist_id | BIGINT | NOT NULL |  |
| pair_id | BIGINT | NOT NULL |  |
| exchange_id | BIGINT | NOT NULL |  |

**triangle_watches (migration 0010, to be dropped)**

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| exchange_id | BIGINT | NOT NULL | FK exchanges, cascade |
| start_asset | TEXT | NULL |  |
| min_net_bps | DOUBLE PRECISION | NOT NULL |  |
| enabled | INTEGER | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |

**latest_quotes** PK(pair_market_id)

| Column | Type | Null | Notes |
|---|---|---|---|
| pair_market_id | BIGINT | NOT NULL | FK pair_markets, cascade |
| bid | DOUBLE PRECISION | NULL |  |
| ask | DOUBLE PRECISION | NULL |  |
| price | DOUBLE PRECISION | NULL |  |
| bid_depth | DOUBLE PRECISION | NULL |  |
| ask_depth | DOUBLE PRECISION | NULL |  |
| route | TEXT | NULL | dex only |
| impact_bps | DOUBLE PRECISION | NULL | dex only |
| fetched_at | BIGINT | NOT NULL |  |

**quote_history** PK(pair_market_id, ts)

| Column | Type | Null | Notes |
|---|---|---|---|
| pair_market_id | BIGINT | NOT NULL | FK pair_markets, cascade |
| ts | BIGINT | NOT NULL |  |
| bid | DOUBLE PRECISION | NULL |  |
| ask | DOUBLE PRECISION | NULL |  |
| price | DOUBLE PRECISION | NULL |  |
| bid_depth | DOUBLE PRECISION | NULL |  |
| ask_depth | DOUBLE PRECISION | NULL |  |

## 3. Proposed (steps 8 and 10)

**opportunities (the renamed watchlist)**

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| type | ENUM(cross, triangular) | NOT NULL | an enum like `exchange_kind` and `market_type`, so a new type is one migration |
| min_net_bps | DOUBLE PRECISION | NOT NULL | was min_gap_bps |
| enabled | INTEGER | NOT NULL |  |
| created_at | BIGINT | NOT NULL |  |

**cross_opportunities**

| Column | Type | Null | Notes |
|---|---|---|---|
| opportunity_id | BIGINT | NOT NULL | PK, FK opportunities, cascade |
| pair_id | BIGINT | NOT NULL | FK pairs, cascade |

**cross_opportunity_exchanges** PK(opportunity_id, exchange_id); the same shape as today's `watchlist_exchanges`, one
row per exchange compared

| Column | Type | Null | Notes |
|---|---|---|---|
| opportunity_id | BIGINT | NOT NULL | FK cross_opportunities, cascade |
| exchange_id | BIGINT | NOT NULL | FK exchanges, cascade |

**triangular_opportunities** one triangle on ONE exchange = exactly three markets, each picked by the user from the
markets table (`pair_markets`)

| Column | Type | Null | Notes |
|---|---|---|---|
| opportunity_id | BIGINT | NOT NULL | PK, FK opportunities, cascade |
| exchange_id | BIGINT | NOT NULL | FK exchanges, cascade; a triangle has one exchange, so it is a column here, not a mapping table |
| market_1_id | BIGINT | NOT NULL | FK pair_markets, cascade; the first leg: its quote asset is the start asset of the result |
| market_2_id | BIGINT | NOT NULL | FK pair_markets, cascade |
| market_3_id | BIGINT | NOT NULL | FK pair_markets, cascade |

**opportunity_events (step 10)** one row per event

| Column | Type | Null | Notes |
|---|---|---|---|
| id | BIGINT | NOT NULL | PK |
| opportunity_id | BIGINT | NULL | FK opportunities, SET NULL on delete (the event outlives the opportunity) |
| user_id | BIGINT | NOT NULL | FK users, cascade |
| type | ENUM(cross, triangular) | NOT NULL |  |
| label | TEXT | NOT NULL | e.g. `USDT → BTC → ETH → USDT` or `buy bybit → sell binance` |
| started_at | BIGINT | NOT NULL |  |
| last_seen_at | BIGINT | NOT NULL |  |
| ended_at | BIGINT | NULL | NULL while it lasts |
| net_bps_start | DOUBLE PRECISION | NOT NULL |  |
| net_bps_max | DOUBLE PRECISION | NOT NULL |  |
| size | DOUBLE PRECISION | NULL | executable size |
| size_asset | TEXT | NULL |  |
| legs | TEXT | NOT NULL | JSON text: per leg market, side, price, size (read back only, never queried) |
| fees_bps | TEXT | NOT NULL | JSON text: the fee of each leg at that moment |
| seen | INTEGER | NOT NULL | 0 = counts in the unread badge |

`user_id` exists only on `opportunities`; the implementations (child tables) never carry it. Today's rule "one cross
watch per user and pair" (UNIQUE(user_id, pair_id)) therefore becomes a trigger on `cross_opportunities` that reads
the owner from the base row. (Decided: keep it.)

There is no `opportunity_markets` table: each type answers `markets()` from its own tables. Cross: the markets of its
pair on its exchanges (`pair_markets` joined with `cross_opportunity_exchanges`, as `watched_markets()` does today).
Triangular: its three markets.

Triggers (like the existing ones): the exchanges of a cross opportunity must have a market for its pair; the three
markets of a triangular opportunity are on its `exchange_id`, are spot, and form a closed loop of assets (A/B, B/C,
C/A in any direction).

Existing watches migrate as: one `opportunities` row each (type cross), one `cross_opportunities` row and its
`cross_opportunity_exchanges` rows copied from `watchlist_exchanges`.

There is no `start_asset` column: market 1 defines the start. The start asset is the QUOTE asset of market 1 (BTC/USDT
gives USDT); the loop is walked both ways from there and both results are priced in that asset.

## 4. Steps owned by this layer (global numbers preserved)

8. Database part: schema migration (`watchlist` becomes `opportunities` with a `type` column, child tables; section 3
   above; checked on a scratch postgres first). The backend removal of `service/cycles.py` and the DEX cycles payload
   is in `docs/backend/plan.md`.
9. Database part: replace `triangle_watches` with `triangular_opportunities` (three market columns, no start_asset).
   The backend tracker and the UI card are in `docs/backend/plan.md` and `docs/frontend/plan.md`.
10. Database part: create `opportunity_events` (columns above), written by `detect`; the unread count reads `seen`.

## 5. Settled points for this layer

- **Opportunity tables:** `user_id` only on `opportunities`; cross exchanges in `cross_opportunity_exchanges`;
  triangular = one `exchange_id` plus three market columns (picked from the markets table); one cross watch per user
  and pair is kept (trigger); `start_asset` is dropped; the start asset is the quote asset of market 1.
- **No `opportunity_markets` table:** each type answers `markets()` from its own tables.
- **Migration mapping:** one `opportunities` row per existing `watchlist` row (type cross), one
  `cross_opportunities` row, `cross_opportunity_exchanges` copied from `watchlist_exchanges`. `triangle_watches` rows
  hold no explicit markets, so they cannot be carried over as triangles; this is the consequence of dropping
  `start_asset`.
- **Language/data:** identifiers (SQL, table/column names, setting keys) stay in code; texts inside SQL files stay as
  they are, the backend maps constraint/trigger errors by constraint name to a key.
- **Events:** an event ends at the first cycle below the threshold; a gap that dips below the threshold and returns is
  two separate events.

## 6. Rules that stay

- Schema changes go into a new numbered file in `data/migrations/postgres/`; an applied migration is never edited.
- A new migration is checked on a scratch PostgreSQL first (start `tests-db`, apply with psql into a throwaway
  database, insert accept/reject cases).
- Everything runs in containers; the real stack is touched only when you say so.
