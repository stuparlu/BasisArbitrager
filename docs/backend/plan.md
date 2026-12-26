# Backend plan — opportunities, triangular, one pricing model (state at 0.22.2)

One plan per layer: this file (backend), `docs/frontend/plan.md`, `docs/database/plan.md`; the matching diagram is
`docs/backend/diagrams/backend.mmd` (engine detail: `docs/backend/diagrams/engine/engine.mmd`).

**Status:** everything in §3 is built and in the images at `0.22.2`; the last full run from the built images against the
`docker/test` clone was backend **338 passed / 23 skipped**, jsdom **ALL OK**, layout **33 / 12**, e2e **4 / 2**. What is
left is §4 — the agreed class rework (small steps, each agreed) and the programme backlog. Read-only: no order placement.
Wording: "circular" and "triangular" are the same thing; UI and code say **Triangular**.

## 1. Decisions that bind this layer

1. **Opportunity is the unit of monitoring.** `opportunity.BAOpportunity` is the interface; `crossexchange/` and
   `triangular/` implement it. The scheduler loads **all enabled opportunities** every cycle; there is no persisted
   queue — each cycle derives its work set from the opportunities and the staleness in memory.
2. **Triangular = exactly three markets of ONE exchange, any market type** (spot, perp, dex). The loop is checked on
   `evaluation.market_assets(m)` (token `chain:address` when the market has token addresses, pair symbols otherwise) — the
   same identity in the service validation, `view().start_asset`, the detector's `find_triangles(start=…)`, the
   `…/history` reconstruction and the DB trigger. Legs are chosen by the user, never auto-created.
3. **One pricing model.** `evaluation.BAEvaluationPricing.evaluate()` is the only place a path is priced;
   `BAEvaluationEdge` is the only edge type; `BAEvaluationTriangleFinder` is the only search (three markets, one venue).
   The generic N-hop cycle finder does not exist.
4. **One memory façade.** `engine/memory/BAMemoryStore` (singleton `memory`) owns every in-memory ingestion object:
   opportunities, the quote board, live books, per-market records. Nothing outside `engine/memory/` imports a part; no part
   issues SQL or calls an adapter.
5. **Quotes are REST only.** Venue websockets were removed in `0.21.0`; the scheduler cycle fetches every adapter within the
   per-exchange budget of `BARestRateLimiter`, and `BARestEngine` is the only module that calls `requests`.
6. **Strings:** one class per file in `backend/common/constants/BA<Type>Constants.py`, read by property
   (`BAErrorsConstants.errors.auth.notLoggedIn`). That includes sentences, log lines, settings texts, adapter messages, route
   paths, dictionary keys, values that get compared, headers, formats, SQL, table/column names and one-character literals; the
   `.sql` migrations, docstrings and values coming from the database or an exchange are exempt. Imports are descriptive,
   never a one-letter alias. Key paths keep the category prefix (`errors.…`, `settings.…`) because the API answer and the
   frontend parity check use them. Every error key must exist in `frontend/js/strings.js` with the same placeholders.
7. **One layout per area:** `engine/{exchange,opportunity,monitoring,memory,notifier}`, `service/`, `repository/`, `entity/`,
   `controller/`, `dto/`, `common/`. Venue adapters sit in `exchange/cex/<venue>` and `exchange/dex/<venue>` and register in
   `exchange.ADAPTERS` (`binance`, `bybit`, `mexc`, `lbank`, `jupiter`).
8. **DEX markets behave like CEX markets** in the UI (no DEX-specific card) and are served by their adapter and settings like
   any other market.
9. **Errors:** never raise a literal; raise `BAAppErrors.<key>`. Constraint and trigger errors are mapped by constraint name
   to a key. An applied migration is never edited — add a new one.

## 2. What exists (0.22.2, verified against the tree)

- `engine/monitoring/orchestrator/` — `BAMonitoringOrchestrator` (singleton `collector`: thread, cadence, `run_cycle`,
  `_pace`, `snapshot`, `configure`, `reset`), `BAMonitoringScheduler` (singleton `scheduler`: `refresh`, `resync`, `run`,
  `_plan`, `_book_items`, `_run_task`, `_run_book`, `_store`, `_board`, `status`) and `BARestRateLimiter` (per-cycle budget +
  semaphores).
- `engine/monitoring/evaluation/` — `BAEvaluationEdge` (`asset_key`, `market_assets`, `buy_edge`, `sell_edge`),
  `BAEvaluationBoard` (one instance, inside memory), `BAEvaluationPricing`, `BAEvaluationPathResult`,
  `BAEvaluationTriangleFinder`.
- `engine/monitoring/detection/` — `BATriangularOpportunityDetector` (start = quote asset of market 1 via `market_assets`,
  rising-edge listeners) and `BACrossExchangeOpportunityDetector`; `monitoring/recording/` writes `opportunity_events` after
  every cycle.
- `engine/memory/` — `BAMemoryStore` + parts: `BAOpportunityMemory`, `BAQuoteMemory` (owns the board), `BABookMemory`
  (demand + ladders), `BAMarketMemory` (replaced the old registry), `BAMemoryPart`.
- `engine/opportunity/` — `BAOpportunity`, `BAOpportunityLoader.load(enabled_only)`, `crossexchange/`, `triangular/`.
- `engine/exchange/` — `common/BAExchange`, `common/BARestEngine`, `common/cex/BACexExchange`, `common/dex/BADexExchange`,
  `common/dex/BADexExchangeSwapQuote`; adapters `cex/binance`, `cex/bybit`, `cex/mexc`, `cex/lbank`, `dex/jupiter`.
- `engine/notifier/` — `BAWebSocketsNotifier` (fan-out, `changed`) + its client; book subscriptions push when `ts` changes.
  The notification layer: `BANotificationHandler` (abstract: `service`, `fields`, `secrets`, `choices`, `required`, `send`,
  `check`, `clean_address`), `BAEmailNotificationHandler` (service `email`, SMTP — the transport only; the recipient is the
  user's entry), `HANDLERS` + `get(service)` in the package `__init__` (one file + one registry line per service) and
  `BAEventNotifier` (queue + one daemon worker thread: `notify`, `deliver`, `flush`, `reset`; singleton `event_notifier`;
  one digest per user, one message per entry). `BAEventsRepository.sync` returns the events it opened.
- `service/` — 20 modules: opportunity/watch services, `BATriangularService` (its `/history` returns the same chart payload as
  `/api/history` — `ts`/`prices`/`routes`/`best`/`stats`/`bounds`/`window` — plus the triangles/windows tables), `BABooksService` (demand only: registers what
  the UI wants and returns the store's ladders with `pending`/`age_s`), `BADashboardService`, `BALiveService`, plus
  exchanges/tokens/pairs/accounts/users/settings/database/auth/reports/history/costs/validation/collector.
- `common/logger/` — `BALogger` (the ONLY writer: `basis_<level>_YYYY_MM_DD.log` per level and day plus `server.log` for every
  level, one lock and one sink per process, pruning of both by `log.retain_days`), `BALogLevel` (NONE 0 … DEBUG 4, a record
  passes when `configured >= record`), `BALogHandler` (takes over uvicorn's loggers and drops their stdout handlers). Nothing
  outside `common/logger/` imports `logging` (enforced by a test); `docker logs` follows `server.log` through the image's
  entrypoint, so the code writes only to the files. Settings group `Logging`.
- Notifiers (event notifications): `entity/BANotifierEntity.py` (`Notifier`), `entity/BAUserNotifierEntity.py` (`UserNotifier`),
  `repository/BANotifiersRepository.py`, `service/BANotifiersService.py`, `controller/BANotifiersController.py` (`router` admin +
  `mine` user) with the DTOs `BANotifiersNewDto`/`PatchDto`/`ConfigDto`/`EntryDto`; tables `notifiers` and `notifier_config`
  (`0017`, the transport's key/value settings) and `user_notifiers` (the addresses each user added). There is no `notify.*`
  setting: a fresh database sends nothing until an admin adds and enables a notifier.
- Migrations `0001`–`0017`; applied on start-up by `BADatabaseMigration`.

## 3. Done (history, one line per step)

| step | what | version |
| --- | --- | --- |
| 1–2 | constants files for backend and frontend, read by key | 0.19 |
| 3–7 | `Opportunity` interface, container/entities/DTOs, cached quotes, scheduler queue of opportunities with per-exchange `match()`, adapter interface, collector owns the cycle, API/DTO/UI for both types | 0.19–0.20 |
| 8 | migration `0011` (`watchlist` → `opportunities` + children), `service/cycles.py` and the DEX `cycles` payload deleted | 0.20 |
| 9 | `triangular_opportunities` (three market ids, no `start_asset`), triangular service/repository/controller, tracker | 0.20 |
| 10 | event log written after every cycle (`opportunity_events`), unread count reads `seen` | 0.20 |
| 12 | constants programme: `common/constants/BA<Type>Constants.py`, one class per file, no literals outside; DTO/service/repository/entity/database renames; `util/` → `common/`; `BAApplication` is a class | 0.20–0.21 |
| 13 | **exchange streams removal**: `engine/feeds/`, adapter stream contract, 12 `feed.*` settings, `BAFeedConstants`, `stream_enabled`, `POST /api/feeds` and the feed UI all gone; scheduler is a one-way REST planner | 0.21.0 |
| 14 | layout: `graph` → `monitoring/evaluation`, `scheduler` → `monitoring/orchestrator` (+ the orchestrator moved in), `BALimiter` → `BARestRateLimiter`, `BACycleFinder` deleted | 0.21.1 |
| 15 | `exchanges/` → `exchange/` (`cex/`, `dex/`), `opportunities/` → `opportunity/`, `BAHttp` → `BARestEngine`, `BASwapQuote` → `BADexExchangeSwapQuote`, `BACexExchange` added, optional EVM adapters (raydium, kyberswap, velora, openocean) deleted | 0.21.1 |
| 16 | memory façade built: `memory` singleton, board inside it, registry → `BAMarketMemory`, books as scheduler plan items, `book.ttl_orderbook_s`/`book.cache_entries` dropped (`0013`), books API demand-only with `pending`/`age_s` | 0.22.0 |
| 17 | `BARestEngine` became the only `requests` importer | 0.22.1 |
| 18 | test stack as a clone of the stack: `docker/test/` (project `basisarbitrager-test`, network `basis-arbitrager-test-net`, alias `testwebsock`, empty DB, `TEST_ADMIN_PASSWORD`); both compose files pin `${VERSION}`, so the clone runs exactly the stack's images and only `basisarbitrager-tests` differs | 0.22.1 |
| 19 | market type gates nothing: `market_assets`, triangular any market type, add form lists every enabled exchange, migration `0014` (trigger without the spot rule) | 0.22.2 |
| 20 | `BALogger`: ordered levels, per-level/day files + `server.log` with timestamps, retention from `log.retain_days`, the `choice` setting type and its dropdown, the uvicorn bridge, the `docker/logs` volume, tests (plan: `docs/backend/logger-plan.md`) | 0.22.13 |
| 21 | reports include triangular arbitrage: shared `analyse_triangle` (all-in leg costs) reused by `/api/triangular/{id}/history`, each opportunity scanned at its own configured level, migration `0016`, report JSON keeps its own headers (`triangles`, `triangles_checked`, `triangles_found`), backup/load/reset include the three new tables | working tree |
| 22 | **notifiers (event notifications)**: migration `0017` (`notifiers`, `notifier_config`, `user_notifiers`), `BANotifiersRepository`/`BANotifiersService`/`BANotifiersController` (admin `router` + user `mine`) and their DTOs, `BANotificationHandler` ABC + `BAEmailNotificationHandler` (SMTP) + `HANDLERS`/`get`, `BAEventNotifier` (one digest per user, one message per entry, one worker thread), `BAEventsRepository.sync` returns the opened events, Admin > Notifiers and the user's Notifications card | working tree |

Deviations worth remembering: `websockets` stays (uvicorn's `/api/ws` and the e2e client need it); `run()` returns
`markets/queued/deferred`; `snapshot()` has no `feeds` key; the suite port exposed four pre-existing bug classes (class read
from a function-only module, `BARouteConstants.External.BA<Venue>`, missing sibling aliases, stale `conftest.py`).

## 4. Open work

1. **Option A — DONE 10 Dec: one object per opportunity, the two old entities died.** `BAOpportunity.from_row(row)` + `markets()`
   + `view()`; every column of the read model becomes an attribute (and never shadows the behaviour), `min_gap_bps` stays the API's
   name for `min_net_bps`. `BACrossExchangeOpportunity.view()` returns the cross payload; `BATriangularOpportunity.view()` builds the
   three markets (labels, addresses), `start_asset`/`start_label` and attaches the tracker's result — `BATriangularService._view()` and
   its `_leg`/`_addresses` helpers are gone. The repositories are SQL-only and return dicts (`BAWatchlistRepository._row`,
   `BATriangularRepository`), `BAOpportunityLoader` is the single read path (`load(user_id, enabled_only, type)` and `get(id)`) and every
   consumer uses it: dashboard, history, reports, access checks, the triangular detector. `entity/BAWatchEntity.py` (`Watch`) and
   `entity/BATriangularEntity.py` (`TriangleWatch`) are deleted with their exports. Verified: backend 340 passed / 23 skipped.
2. **Class rework** of what is still module-level functions (`service/` 21 files, `repository/` 17, `controller/` 17; `dto/` is already
   one class per file). **Attempted 10 Dec as a bulk transform and reverted**: wrapping a module's functions into `@staticmethod`s of a
   class named after the file breaks every module that used the module ALIAS to reach a non-class name — sibling helpers and constants
   (`route_net`, `_Run`, `GAP_FACTOR`), the `vacuum` the tests patch, and even the module's own unqualified calls. It has to go module
   by module, and the same step must repoint its importers (class import) and its own cross-references (`X.f()`) — one module and its
   consumers, verified by the suite before the next one.
3. Programme backlog: reports from events, lot step and minimum order size, auto-trading layer (separate plan), prediction
   model only after enough `quote_history` (an earlier directional test showed no edge after fees).
4. **`BALogger`** — one class that does all logging, levels as an ordered enum, per-level/per-day files + `server.log` with
   timestamps, retention from `log.retain_days`, settings in the DB. Plan (design, format, steps, open questions):
   `docs/backend/logger-plan.md`.

**State at 9 Dec (kept for the record; §4.1 is done now):** §4.1 today — `entity/BAWatchEntity.py` (`Watch`) is still used by
`repository/BAWatchlistRepository.py` (`_watch`), `entity/BATriangularEntity.py` (`TriangleWatch`) still by `repository/BATriangularRepository.py`;
`BAOpportunity` stores `self.row` and reads four fields, the two subclasses hold only `type = …`, `view()` raises `NotImplementedError` in
the base and `BATriangularService._view()` shapes the JSON. Already satisfied: no repository imports `engine`. §4.2 — `service/` 21 files /
116 functions / 4 classes, `repository/` 17 / 111 / 0, `controller/` 17 / 62 / 0 (`dto/` is already one class per file).

## 5. Rules that stay

- Everything runs in containers; the real stack is touched only when he says so.
- No parallel pipelines: one collector cycle, one board, one memory, one history writer, no second fetch path.
- Docs, diagrams and the `basisarbitrager` skill change in the same pass as the code.
