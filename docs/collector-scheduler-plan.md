# Collector scheduler plan (queue with parallel runners)

Status: PLAN ONLY, nothing built. Written after the backend restructure (feeds package, exchanges/common + one folder per exchange).

## Problem
`Collector.run_cycle` fetches every watched market that has no fresh stream value, in one pass, with `collector.workers` threads, then waits `collector.interval_s`.
With 100s of rows the pass takes longer than the interval: the real period is interval + fetch time, one slow venue delays every other, and bursts hit the exchanges.

## Design
1. **The work unit is a watchlist row, not a market.** A row needs both legs close in time (the gap is computed from them), so a runner fetches both legs of a row back to back.
2. **Queue ordered by staleness.** Each tick the scheduler takes the rows whose newest quote is oldest, up to a budget. Staleness of a row is bounded by `rows / budget`; "infinite" rows means slower refresh, not a slower tick. The tick stays fixed (`collector.interval_s`, 5 s).
3. **Budget per exchange, not per runner.** A limiter per venue (requests per second and concurrent requests) is shared by all runners, so N runners cannot all hit Jupiter at once. Values are DB settings next to the other venue limits (`feed.<exchange>.*` style, edited on Admin > Exchanges); no limit lives in code.
4. **Parallel runners.** Runners claim rows from the queue (a row is claimed until its fetch ends, so two runners never fetch the same row). Number of runners = setting (replaces `collector.workers`).
5. **Batch first.** Where a venue has an all-markets endpoint (Bybit tickers, Binance bookTicker) one call per venue and market type fills every row of that venue; those markets cost one budget unit per call, not per market. Adapter hook: `fetch_many(markets)`, default loops `fetch`. Jupiter stays per market.
6. **One owner for every market, websocket included (revised).** Today two places decide independently from `watched_markets`: `Feeds._plan` (who streams, re-planned every 5 s) and `run_cycle` (who gets REST, decided per cycle by asking `feeds.quote`). They can disagree for a few seconds and the state of a market is spread over `LiveStore`, `Conn.state`, `Feeds._info` and `Collector.errors`. New shape:
   - The scheduler keeps ONE registry: market id -> `{mode: stream|rest, source, last_quote_ms, error}`. Status, errors, staleness and the UI read only this.
   - Mode is decided in one place per tick: stream if the exchange is streamable, enabled, switches on, and under `feed.<ex>.max_markets`; else rest. Hysteresis: a stream market whose value is older than `feed.stale_s` is served by REST for that tick and goes back to stream when fresh again (no flapping every cycle).
   - Every watched row is a queue item, stream or rest. For a stream market the "fetch" is a read from `LiveStore` (cost 0, no venue budget, no thread needed); for a rest market it is the HTTP call. Same claim, same write, same staleness metric. There is no side path.
   - `Feeds` shrinks to the connection executor: it receives the stream assignments from the registry and opens/closes/resubscribes `Conn`s (limits `max_streams`, `max_age_s`, reconnect backoff stay there). It no longer reads the watchlist itself, so there is a single plan, and `resync()` just marks the registry dirty.
   - Live order books (`BookConn`) stay a separate on-demand path (viewer-driven, not part of history), but are registered in the same registry/status.
7. **Staleness is visible.** The UI shows each quote's age; alerts/gap calculations ignore a leg older than a setting (`collector.max_quote_age_s`). Collector state reports queue length, oldest age, per-venue budget use, and cycles that overran.

## Where this lives in code (today)
- Subscriptions (what streams): `engine/feeds/supervisor.py` `Feeds._plan` (cap `feed.<ex>.max_markets`, chunk `feed.<ex>.max_streams`), applied by `_reconcile`, run by `_main` every `PLAN_EVERY_S` (5 s) or at once on `Feeds.resync()` (called from `controller/deps.py` `announce` after every successful write).
- Connections: `engine/feeds/quote.py` (`Conn`), `engine/feeds/book.py` (`BookConn`).
- Freshness: `engine/feeds/store.py` `LiveStore` (last quote + receive time per market id); `Feeds.quote(mid)` (supervisor.py) returns it only while the connection is live and younger than `feed.stale_s`.
- Today's cycle: `engine/collector.py` `Collector.run_cycle`.

## Writes
DECIDED: parallel writers, one transaction per runner per tick. Saving is sequential today only for a historical reason (an old single-writer database); on PostgreSQL every `tx()` opens its own connection. Each runner collects its results and writes them in ONE transaction (`executemany`) instead of one per market. Order does not matter: `latest_quotes` and `quote_history` upsert per `(market, ts)`. Two runners never share a row (claim), so there is no write conflict. Watch the connection count: runners + request threads must stay under the PostgreSQL connection limit.

## TODO: database connection setting
Admin setting for the number of database connections (cap on concurrent `tx()` connections; runners + request threads + feeds share it). Today every `tx()` opens its own connection with no cap. Build with the scheduler: a bounded pool sized by the setting, runners count validated against it, shown on Admin > Overview Database card. Setting key and default to be decided (suggest `db.max_connections`, default 20, below PostgreSQL `max_connections`).

## Assumptions used while building (change them here if wrong)
Open questions 1-5 below are answered provisionally: budget = requests per second per venue plus concurrent cap; budgets on Admin > Exchanges; `collector.runners` replaces `collector.workers` when the scheduler lands; max quote age default 3 x interval; batch endpoints first (done as step 1).

## Open questions (decide before building)
1. Budget unit: requests per second per venue only, or also concurrent requests?
2. Settings for budgets: on Admin > Exchanges (per venue) - same place as the websocket limits?
3. `collector.workers` replaced by `collector.runners`, or kept as the global cap?
4. Max quote age default for gap calculations (suggest 3 x interval).
5. Batch endpoints first (step 5) as its own earlier step, since it cuts requests the most?

## Order of work
Progress: step 2 BUILT (not run, no tests): `engine/scheduler/` (`registry.py` one record per market: mode/last quote/error; `limiter.py` per-exchange budget per cycle = `sched.<ex>.rps` x interval and `sched.<ex>.concurrent` cap; `scheduler.py` the cycle). `Collector.run_cycle` now only calls `scheduler.run` and records the outcome; the loop starts cycles `interval_s` apart (overruns counted in state). Runners = `collector.workers` (key kept, relabelled "Runners"); each runner stores its fetched markets in ONE transaction (`quotes.save_many`, falls back to per-market saves when a market was deleted meanwhile). Streamed markets are stored by the cycle thread (no request, no budget). `Feeds` no longer reads the watchlist: `Feeds.set_watched` receives it from the scheduler (every cycle and after every API write via `scheduler.resync()` in `controller/deps.announce`). Queue items: all due markets of a batch exchange (one call), or the due markets of one pair on other exchanges; stalest first; what exceeds an exchange's budget waits (`deferred`). `collector.snapshot()` gains `scheduler` (registry counts, oldest quote age, queued/deferred, per-exchange budget use) and `overruns`.
Step 4 DONE (UI, not run, no jsdom/e2e): dashboard stale limit = setting `collector.max_quote_age_s` (was a hard-coded 60 s) with 'not used' next to the age, collector line shows oldest quote / waiting for budget / overruns; Admin > Overview has a Scheduler card (registry counts, per-exchange requests used and budget left) and the Database line shows connections used of limit.
Follow-up DONE (same session, not run): `jupiter.fetch_pause_s` and its sleep REMOVED (the limiter replaces it; `Exchange.calls_per_fetch`, Jupiter = 3, is what the scheduler charges per market). `db.max_connections` (default 20): `db/gate.py` caps concurrent `tx()` connections, a nested tx in the same thread takes no second slot, waiting threads give up after 30 s with RuntimeError (502); the cap is pushed in by `repository.settings` when the cache loads; Admin database info has `connections {limit, used}`. `collector.max_quote_age_s` (default 30 s, 0 = off): `watch_view` marks a leg `stale` and leaves it out of routes and alerts (still shown). Admin > Exchanges has a "Request budget: <exchange>" card per exchange with `sched.*` settings (hidden from Admin > Settings). The stream cap (`feed.<ex>.max_markets`, `max_streams`) was already editable in the "Websocket limits" card.
Deviations (older, partly resolved above): (a) the stream CAP (`feed.<ex>.max_markets`, `max_streams`) is still decided inside `Feeds._plan`; the registry mode follows what `feeds.quote()` really serves. (b) The `sched.*` settings appear under Admin > Settings (groups "Scheduler: <exchange>"); moving them to Admin > Exchanges is frontend work, not done. (c) DB connection setting (TODO above) not built. (d) Jupiter's own `jupiter.fetch_pause_s` sleep inside `fetch` still applies on top of the budget. (e) `collector.max_quote_age_s` (step 4) not built.
Step 1 DONE (`Exchange.batch` + `fetch_many`; Bybit `/v5/market/tickers` per (base, category), Binance `bookTicker?symbols=[..]` per base with per-market fallback on HTTP 400; `Collector.run_cycle` calls one `fetch_many` per batch venue, per-market tasks for the rest). Not run, no tests yet.

1. `fetch_many` + batch endpoints (Bybit, Binance). 2. Scheduler: queue, claim, tick, per-venue limiter. 3. Registry + stream assignments: `Feeds` takes its plan from the scheduler (item 6). 4. Staleness in state/UI/gap calculations. 5. Batched writes. 6. Tests (last, per the refactor rule).
