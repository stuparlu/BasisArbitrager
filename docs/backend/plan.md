# Backend plan — opportunities, triangular arbitrage, clean classes

Split into one plan per area: `docs/backend/plan.md`, `docs/frontend/plan.md`, `docs/database/plan.md`
(the matching diagram is `docs/backend/diagrams/backend.mmd`). This file owns the backend work.

Status: PLAN AGREED. Steps 1-10 DONE (code + static checks; migration 0011 and the event repository checked on scratch
postgres). Step 11 (class rework, small steps) remains; no test run yet.
Wording: "circular" and "triangular" are the same thing; the UI and the code say **Triangular**.
Read-only: no order placement. We work in small steps, one at a time, each agreed before it starts.

## 1. Decisions that bind this layer

1. **Backend:** `Opportunity` is an interface; `CrossExchangeOpportunity` and `TriangularOpportunity` implement it.
   **The collector queue holds only Opportunity objects.** Each exchange/DEX adapter already knows how to fetch its
   own markets; the queue hands the opportunity to the scheduler and the scheduler uses the adapter that matches each
   market (interface defined in step 7).
2. **Triangular opportunity** = a set of pairs on ONE exchange; both directions of every closed loop are tried.
   Legs are chosen by the user, never auto-created.
3. **Strings:** one constants file for the frontend and one for the backend (separate concerns), grouped by category;
   code reads strings by key, never hardcoded. This covers UI texts, backend error texts, settings labels and help
   texts, log lines and messages. Backend errors reach the UI as a key plus parameters and the frontend prints the
   text, so the texts are not the same strings as in the backend.
4. **Class rework:** the whole backend and frontend, but only in small steps. For now only what this plan lists.
5. **DEX markets** look and behave like CEX markets in the UI; there is no DEX-specific card.
6. Earlier rules that stay: no parallel pipelines (reuse collector, feeds, board, history); no auto-created leg pairs;
   detected events must be stored (event log, step 10).

## 2. What exists today (verified)

- Backend is mostly modules of functions (`service/BA*Service.py`, `repository/`, `controller/BA*Controller.py`). Classes today: `Collector`,
  `Scheduler`, `Registry`, `Limiter`, `Feeds`, `QuoteBoard`, the exchange adapters, entity dataclasses, `Triangular`
  (tracker).
- The scheduler's queue holds MARKETS (grouped per exchange for batch fetches, per pair otherwise), built from
  `quotes.watched_markets()` from the `watchlist` table (one row per user and pair, with an exchanges list).
- Gap maths is in three places: cross in `service/BADashboardService.py`, the removed DEX cycles (`service/cycles.py`), triangles in
  `engine/triangular.py`.
- Triangular today is a second entity (`triangle_watches`, its own page, its own tracker); its legs only work if the
  pairs are also cross entries on the watchlist; its events are not stored.

## 3. Target design

**Opportunity (backend interface)**, one object per entry:

- `type`, `id`, `user_id`, `enabled`, `min_net_bps`
- `markets()`: the markets it needs quoted (see 'Markets, pairs and exchanges' below). The scheduler collects these
  from all queued opportunities, removes duplicates (a market shared by two opportunities is fetched once) and keeps
  batching per exchange.
- `evaluate(board, now)`: reads the QuoteBoard and returns the current result (cross: routes; triangular: triangles).
- `view()`: the data its card shows (pushed to the browser).
- `detect(result)`: rising-edge detection, returns events to store.

A registry builds the objects from the database. A third type later = one new class.

**Markets, pairs and exchanges (decision proposed).** The thing that gets quoted is a *market* = one pair on one
exchange (`pair_markets` row; `latest_quotes` and `quote_history` are keyed by it). Cross uses one pair on several
exchanges, triangular several pairs on one exchange. Both are therefore a SET OF MARKETS, and that is the only thing
the interface exposes (`markets()`): the scheduler, the board and the history need nothing else. `pair` + `exchanges`
(cross) and `exchange` + `pairs` (triangular) are facts of the subclasses, used by their own `evaluate`, `view` and
card, not part of the interface. Each type answers `markets()` from its own tables (see
`docs/database/plan.md` §3). Recommended: interface = `markets()` only.

## 4. Steps owned by this layer (global numbers preserved)

3. **DONE:** Backend constants: one file `backend/strings.py` (categories: errors, common, settings, log, feeds, ws,
   accountCheck), read as properties (`T.errors.exchanges.exists`). `common/dependencies/errors/` holds the coded errors
   (`BadRequest` 400 / `NotFound` 404 / `Forbidden` 403 / `Upstream` 502 / `HttpError(status)`), subclasses of the
   builtins they were raised as; the API answer is `{detail: <text>, error: {key, params}}` and `common/dependencies/BAAppErrors.py`
   maps them. **No exception** (his order): every raise, log line and `print`, every settings group/label/unit/help,
   the adapter and account-check messages, the feed-state reasons and the websocket close reasons come from the file.
   Identifiers stay in code because they are data, not sentences: SQL, table/column names, setting keys, stream
   topics, date formats, HTTP headers, and the parameter values that ARE field names (`what=` labels such as
   `market_symbol` now come from `errors.common.what.*`). `repository._util.need()` maps a table to its noun, so no
   caller passes one. `test_errors.py`: structure, coded answers, every `T.*` reference exists, no unused text,
   backend↔frontend key and placeholder parity, settings texts read from the file, and an AST check that no
   raise/log/print carries a sentence. (Superseded by step 12: the file split and the identifier rule changed.) Tests image rebuilt: 394 backend tests, 98 jsdom checks, 45 layout checks pass
   (e2e skipped: no password). The frontend and backend images were rebuilt too (0.18.0); his running stack keeps
   serving the previous ones until he recreates those containers.
7. **DONE (code):** `backend/engine/opportunities.py` holds `Opportunity` (`markets/evaluate/view/detect`), `CrossExchangeOpportunity`
   and `TriangularOpportunity`; `Scheduler.refresh()` loads the objects and dedups their markets (one fetch per market).
8. **DONE (code):** migration `0011_opportunities.sql` (opportunities + per-type children + events, existing watches copied);
   `repository/watchlist.py` now reads/writes the cross tables while keeping the old API fields; `service/cycles.py`, the
   dashboard `cycles` payload and the `cycles.*` settings are removed. `repository/opportunities.py` is the all-types read model.
9. **BACKEND DONE (code):** `triangular_opportunities` (three market ids, no start_asset), `repository/triangles.py`,
   `service/BATriangularService.py` validation/history, the tracker scans exactly those three markets and starts at the quote asset
   of market 1; `TriangleNew` takes `market_ids`. Frontend card/subtab still to do.
10. **DONE (code):** event log written by `engine/events.detect` after every collector cycle (cross from the QuoteBoard,
    triangular from the tracker), `repository/events.py` opens/touches/closes rows, `/api/events` + `/api/events/seen`,
    and the Events view with the unread counter. No test run yet.
12. **IN PROGRESS — the constants programme (his order, 9 Dec).** `backend/strings.py` is gone: `backend/common/constants/` holds one
   class per file, the class named like the file (`BAErrorsConstants.errors.auth.notLoggedIn`). The machinery (`Msg`, `Group`,
   `leaves`) moved to `backend/common/text/`. **Supersedes step 3's identifier rule: every string moves**, not only sentences —
   route names, dictionary keys, values that get compared, headers, formats, SQL, table/column names. "One class per file";
   "imports descriptive, never a one-letter alias"; "every category its own file"; one-character literals move too.
   Text files: `BAErrorsConstants`, `BACommonConstants`, `BASettingsTextConstants`, `BALogConstants`, `BAFeedConstants`,
   `BAWebSocketConstants`, `BAAccountCheckConstants` (done, leaves identical to the old `TEXTS`, key paths unchanged).
   Identifier files, still to write: `BARouteConstants`, `BADatabaseConstants`, `BASqlConstants`, `BASettingKeyConstants`,
   `BAHttpConstants`, `BAVocabularyConstants`, `BAFieldConstants`, `BAPatternConstants`, `BAEnvironmentConstants`.
   Size measured: 1855 literals outside the text file. Order: routes → setting keys → http → vocabulary → field keys →
   SQL/database names → patterns/environment. Diagram: `docs/backend/diagrams/strings.mmd`. Not in the files: the `.sql`
   migration files, docstrings, values that come from the database.
   **2 DONE (routes):** `BARouteConstants.py` — one inner class per controller (PREFIX + LOGIN/LOGOUT/ME/PASSWORD, LIST/CREATE/
   DETAIL/ITEM, …) plus `External.<Exchange>` for the third-party API paths. All 16 controllers and 7 adapters read it; the
   route table was proved identical to HEAD (64 method+prefix+path triples, set comparison). Left for later steps: the
   hardcoded host `TOKENS_API` (kyberswap) and `DATA_BASE` (raydium) belong with the exchange vocabulary, the socket dir with
   the environment step.
   **3-8 DONE (9 Dec):** every remaining string is in the folder — 16 classes: `BASettingKeyConstants` (35 static keys + 17
   templates like `FEED_MAX_STREAMS.format(exchange=…)`; the 95 registry keys are unchanged), `BAHttpConstants` (33),
   `BAVocabularyConstants` (69), `BADatabaseConstants` (27), `BAEnvironmentConstants` (17), `BAPatternConstants` (44),
   `BAFieldConstants` (249), `BASqlConstants` (159 statements/fragments, named by verb+table: `SELECT_ACCOUNTS_BY_USER`).
   Proof, not a claim: a checker compared every module with its pre-change copy and matched **every string value**
   (literals + resolved constants) — 144 modules, 0 differences; **0 standalone string literals** remain outside
   `common/constants`; `compileall` clean; every constants reference resolves; all 49 host-importable modules import,
   the rest stop only on the third-party libs the host lacks (psycopg, …). Two bugs caught by that check and fixed:
   `.join` eaten on two lines (ast offsets are UTF-8 bytes, the `→` glyph shifted the slice) and a `:,.2f` format spec
   replaced inside an f-string.
   **Tests closed (his order: mark stale, revisit someday):** the 23 backend tests that drifted with steps 8-10 carry
   `@pytest.mark.skip(reason="STALE: …")`, the two jsdom files (`feeds`, `views`) and the unused frontend key
   `dashboard.badge.gap` exit with a "stale" line unless `RUN_STALE_FRONTEND=1`, and four layout tests carry the same skip
   Everything is found with `grep -rn "STALE" app/tests`. Last full run (tests image 0.19.0): backend **372 passed,
   23 skipped**, jsdom **33 passed, 12 skipped**, layout green, e2e skipped (empty `TEST_ADMIN_PASSWORD` — his docker/.env
   password does not match the running admin).
   **DTOs renamed to the controller convention (9 Dec):** `backend/dto/` now holds 25 files, one class per file, the file named
   after the class, `BA<Area><Action>Dto` with `<Area>` = the controller that takes it (`BAWatchlistNewDto` ↔ `BAWatchlistController`,
   `BAExchangesPatchDto` ↔ `BAExchangesController`, `BAAuthenticationLoginDto`, …). Each controller imports its own DTO modules
   (`from ..dto.BAWatchlistNewDto import BAWatchlistNewDto`); the `dto` package has no barrel re-export any more. Proof: a checker
   compared every model's fields, annotations AND defaults with `HEAD:backend/dto/*.py` — 25 models, 0 differences (it caught a
   lost `StrictInt` and a `min_gap_bps` default that a hand rewrite had changed); the folder holds exactly the 25 expected names;
   diagram `docs/backend/diagrams/dto/dto.mmd` rewritten; suite green (372 passed, 23 skipped).
   **Services renamed (9 Dec):** `backend/service/` holds 20 modules named `BA<Name>Service.py` — `BAAccessService`, `BAAccountsService`,
   `BAAuthenticationService`, `BABooksService`, `BACollectorService`, `BACostsService`, `BADashboardService`, `BADatabaseService`,
   `BAEventsService`, `BAExchangesService`, `BAHistoryService`, `BALiveService`, `BAPairsService`, `BAReportsService`, `BASettingsService`,
   `BATokensService`, `BATriangularService`, `BAUsersService`, `BAValidationService`, `BAWatchlistService` (auth → Authentication, the
   rest keeps its controller's name). Controllers and the cross-service imports read them by module (`from ..service.BAWatchlistService
   import BAWatchlistService as service`), so the call sites did not change. Static checks: `compileall` clean, every relative import
   resolves, no `service.<old>` reference left. Not yet done (tests are edited in one closing pass): 18 test files / 40 imports still say
   `from backend.service import <old name>`.
   **Repositories renamed (9 Dec):** 16 modules in `backend/repository/` — `BAAccountsRepository`, `BAAuthenticationRepository`,
   `BABootstrapRepository`, `BADatabaseRepository`, `BAEventsRepository`, `BAExchangesRepository`, `BAOpportunitiesRepository`,
   `BAPairsRepository`, `BAQuotesRepository`, `BAReportsRepository`, `BASettingsRepository`, `BATokensRepository`,
   `BATriangularRepository`, `BAUsersRepository`, `BAWatchlistRepository`, and `BARepositoryUtil` (the `need/now/readable` helpers).
   Every importer (`service/*`, `engine/*`, the two controllers that read settings) now reads the module path
   (`from ..repository.BAWatchlistRepository import BAWatchlistRepository as repo`) and the package `__init__` lists them.
   Static checks: `compileall` clean, every relative import resolves, no old name left. Diagrams `repository.mmd`, `service.mmd`
   (repo boxes), `backend.mmd` updated. Still open: 17 test files / 41 `from backend.repository import <old>` lines.
   **Entities renamed (9 Dec):** `backend/entity/` holds 9 modules named `BA<Name>Entity.py` — `BABaseEntity` (class `Entity`),
   `BAAccountEntity`, `BAExchangeEntity`, `BAPairEntity` (`Pair`, `PairMarket`, `MARKET_TYPES`), `BASettingEntity` (`Setting`,
   `SETTINGS`, `BY_KEY`), `BATokenEntity`, `BATriangularEntity` (`TriangleWatch`), `BAUserEntity`, `BAWatchEntity`. The class keeps
   the domain name (a `User` stays a `User`; only the module carries the layer suffix). Nothing imports the submodules directly —
   `entity/__init__.py` re-exports the same names, so call sites did not change. Static checks: `compileall` clean, imports resolve.
   Diagram `entity.mmd` states the file↔class mapping in its header.
   **The 23 failures seen in that run were old drift, not this rework:** `service.cycles` gone (test_graph), `watchlist` → `opportunities`
   (test_pairs_watchlist, test_quotes_collector), triangular takes `market_ids` (test_triangular), `/api/events` missing from `ROUTES`
   (test_app), migration 0011 makes 11 (test_database, test_schema). The run also found three real bugs of THIS rework, fixed:
   `api_base + CONSTANT + self._chain(chain)` concatenates an int where the old f-string stringified it (openocean ×2, velora) — `str()`.
   **Closed afterwards:** those 56 fragments inside f-strings were converted too (`f"{st:8}"` became `f"{st:8}"` only for the spec; text parts became
   `{BAPatternConstants.SPACE}` etc., SQL fragments got `BASqlConstants` entries, `'totalEquity'` became `BAFieldConstants.TOTAL_EQUITY`).
   What remains literal is only a **format spec** (`{st:8}`, `{min:g}`, `{x:,.2f}`) — Python allows no expression inside a spec. Three of those
   were damaged by a blind replacement during this pass and restored; the f-string-format-spec rule is now a test.
11. Backend part: class rework of the rest of the backend, in small steps.
   **Database layer renamed (9 Dec, his names):** `backend/db/` is `backend/database/` (`db` is an abbreviation, spelled out like
   `ws` → `WebSockets`), one class per file, the file named after its class: `postgres.py` → `BAPostgresUnixDriver.py`
   (`PostgresDatabase` → `BAPostgresUnixDriver`: it opens the connection over the UNIX socket), `BAPostgresAdapter.py`
   (`BAPostgresConnection` → `BAPostgresAdapter`: it adapts the dialect — `?` placeholders, RETURNING id on INSERT, `lastrowid`),
   `BAPostgresCursor.py` (`BAPostgresCursor`), `BAPostgresRow.py` (`BAPostgresRow`, its `factory` is the psycopg `row_factory`),
   `gate.py` → `BADatabaseGate.py` (`Gate` → `BADatabaseGate`), `migrate.py` → `BADatabaseMigration.py` (functions only, parameters
   `db` → `driver`); `__init__.py` keeps the same exported names (`tx`, `init`, `engine`, `applied`, `vacuum`, `size`, `IntegrityError`,
   `DatabaseError`, `set_max_connections`, `connections`), so importers only changed `..db` → `..database` (18 modules). CLI is now
   `python -m backend.database.BADatabaseMigration [status|up]`. Fixed numbers of that layer moved to the new
   `common/literals/BADatabaseLiterals.py` (his order: literals get their own folder, `common/literals/BA<Type>Literals.py`), so
   `WAIT_S = 30`, the gate's default 20, `connect_timeout=10` and the retry `sleep(1)` live there. Diagrams
   `docs/backend/diagrams/database/{database,tx-flow}.mmd` (new folder), `backend.mmd` DL node and `docs/database/diagrams/migrations.mmd`
   updated; the old `diagrams/db/` folder deleted. Static checks: `compileall` clean, no old name left in `backend/`. TWO THINGS OPEN:
   (a) the tests still import `backend.db` (17 files) and patch `backend.db.gate.WAIT_S` — closing pass; (b) **the working tree does not
   import at all, independent of this step:** 80 import lines written by the earlier service/repository rename read a class from a
   function-only module (`from ..service.BAAccessService import BAAccessService as access`, same for repositories and engine), while HEAD
   used module imports (`from ..service import access, accounts as service`). Those modules define functions only, so the import raises
   ImportError; the fix is one mechanical pass back to module imports. `0001_initial.sql` still names `backend.db.migrate` in a comment
   (applied file: editing it changes the checksum) — left alone.
   **`util/` dissolved into `common/` (9 Dec, his names):** no `util` folder any more; each concern is its own folder with one class per
   file, the file named after its class, and a package `__init__` that re-exports so a call site is one line.
   `common/dependencies/errors/`: `BACodedError` (base: msg/key/params, `body()`), `BABadRequestError` (ValueError 400),
   `BANotFoundError` (LookupError 404), `BAForbiddenError` (PermissionError 403), `BAUpstreamError` (RuntimeError 502), `BAHttpError`
   (explicit status + headers) — and `BAAppErrors.py` (the HTTP mapping) moved in beside them. `common/text/`: `BATextMessage`
   (was `Msg`, `key` + `fill()`), `BATextGroup` (was `Group`, plus `leaves()` as a static method). `common/security/`:
   `BAPasswordHasher` (was `util/security.py`: `hash_password`, `verify_password`, `new_token`, `token_hash`, `random_password` as
   static methods). Numbers went to `common/literals/`: `BASecurityLiterals` (scrypt N/R/P, dklen, salt/token/password bytes, the
   1024-char cap, maxmem factors) and `BAHttpLiterals` (400/401/403/404/429/502). 51 backend modules rewired by one script; 18
   `from ..util.errors import …` lines became `from ..common.dependencies.errors import …`, 7 constants files read
   `from ...common.text import BATextGroup`, 3 modules read `BAPasswordHasher`, `BASettingEntity`/services switched to the BA class
   names, `app.py` imports `BAAppErrors` from the new folder (mode 444 restored). Proof on the host (the three packages need no
   third-party lib): import of all six errors, subclasses still ValueError/LookupError/PermissionError/RuntimeError, statuses
   400/404/403/502, `HttpError(429, …, headers)` keeps its headers, `body()` = `{detail, error:{key, params}}` with
   `errors.exchanges.exists`, `BATextGroup` read-only + key paths + `leaves`, hash `scrypt$16384$8$1$…` verifies and rejects a wrong
   password, tokens/`token_hash` unchanged. `compileall` clean, no `util` reference left in `backend/`, static checker reports no new
   unresolved import. Diagrams: new `docs/backend/diagrams/common/{errors,text,security}.mmd`, `util/util.mmd` deleted, `backend.mmd`
   and `strings.mmd` updated. OPEN (tests edited in one closing pass): tests import `backend.util.*` — `test_errors.py`
   (`Msg`, `BadRequest`, `HttpError`, `NotFound`), `test_auth.py`/`conftest.py` (`security`), and the class-name renames hit every
   test that raises or catches them.
   **The application is a class (9 Dec, his order):** `backend/app.py` and `backend/engine/lifespan.py` are gone. `backend/BAApplication.py`
   holds `class BAApplication(FastAPI)`: `__init__` sets the title (`BAVocabularyConstants.APP_NAME`) and `lifespan=self.lifespan`,
   registers `BAAppErrors` and includes every router; `lifespan` is a method (`@asynccontextmanager`) — `database.init()`,
   `bootstrap.seed_defaults()`, `collector.start()`, and `collector.stop()` in a `finally`; the module ends with
   `application = BAApplication()`. Uvicorn target is `backend.BAApplication:application` (backend Dockerfile CMD).
   The bound-method lifespan was proved on the host with FastAPI 0.133.1 / Starlette 1.3.1: the router holds the bound method and
   start → yield → stop run in order. `compileall` clean. OPEN: tests import `backend.app:app` (`test_app.py`, `test_ws.py`,
   `conftest.py`) — closing pass.
   **Engine reworked (9 Dec, his orders):** one class per file, the file named after the class, engine classes `BA` + full word
   (`BACollector`, `BATriangular`, `BAHub`/`BAHubClient`, `BAFeeds`, `BAQuoteConnection`, `BABookConnection`, `BALiveStore`,
   `BAFeedClock`, `BARecycle`, `BAScheduler`, `BARegistry`, `BALimiter`, `BAQuoteBoard`, `BAEdge`, `BAPathResult`,
   `BAEvaluator`, `BATriangleFinder`, `BACycleFinder`, `BAExchange`, `BABookStream`, `BABookGap`, `BADexExchange`, `BAEvmAggregator`,
   `BASwapQuote`, `BAHttp`, `BABinance`/`BABinanceBook`, `BABybit`/`BABybitBook`, `BAJupiter`, `BARaydium`, `BAKyberSwap`,
   `BAOpenOcean`, `BAVelora`, `BAOpportunity`/`BACrossExchangeOpportunity`/`BATriangularOpportunity`/`BAOpportunityLoader`,
   `BAEventDetector`). The singletons live at the bottom of their class module (his choice over re-exporting them from the package);
   the package `__init__`s stay barrels that re-export the new names, so `from ..engine import collector` and
   `from ..engine.graph import board, evaluate` keep working outside the layer. `graph/cycles.py` was NOT folded (his order): it is
   `BACycleFinder.py`. `feeds/common.py` became `BAFeedClock.py` (`now_ms`) + `BARecycle.py`. Engine numbers went to
   `common/literals/BAEngineLiterals.py` (loop/pacing sleeps, join timeouts, plans, hub slots, search max_len/limit, socket sizes,
   backoff jitter). The engine's repository imports were pointed at the repository PACKAGE (`from ...repository import
   BASettingsRepository as settings`): the earlier rename had left them reading a class from function-only modules, so engine was
   unimportable; 23 engine modules fixed, and every engine file now imports `common/...` with the right depth. Proof: `compileall`
   clean; the project's checker reports NO unresolved import inside `backend/engine/` (the 90 it still lists are the untouched
   service/repository lines) and no `adapter.py` / old module name is left. A runtime import on the host is impossible (`psycopg`
   is not installed), so the engine's behaviour rests on the container run. Diagrams: `engine.mmd` and the 12 engine sub-diagrams
   rewritten; `entity.mmd` kept its `Exchange` (the domain name). OPEN: 13 test files / 40 references import `backend.engine.*`
   by old module and class names — closing pass.
   **Monitoring and notifier folders (9 Dec, his names):** `engine/monitoring/` = `BAMonitoringOrchestrator.py` (was
   `BACollector.py`, class `BAMonitoringOrchestrator`, singleton still `collector`); `engine/monitoring/detection/` =
   `BAOpportunityDetector.py` (abstract `hits(opportunity, now_ms)`), `BACrossExchangeOpportunityDetector.py` (NEW — the cross
   equivalent did not exist: its logic was inline in the event detector as `_cross_hits`), `BATriangularOpportunityDetector.py` (was
   `BATriangular.py`; `run`, `_scan`, `_track`, `result`, `hits`, `listeners`; singleton `triangular`); `engine/monitoring/recording/`
   = the event writers (his order): `BAOpportunityEventRecorder.py` (my name for the old `BAEventDetector` — it no longer detects,
   it records; the next writer goes here too); `engine/notifier/` = `BAWebSocketsNotifier.py` (was `BAHub.py`,
   singleton `hub`) + `BAWebSocketsNotifierClient.py` (was `BAHubClient.py`). The recorder picks the detector by `opportunity.type`;
   the dashboard's route numbers stay in the service (display, not detection). `engine/__init__.py` re-exports the same names, so the
   only outside change is the websocket controller (`BAWebSocketsNotifierClient`). Verified: `compileall` clean, no unresolved import
   inside `engine/`, every class matches its file name. Diagrams: `engine.mmd` (MONITORING + NOTIFIER blocks, new CROSS node),
   `hub.mmd` → `notifier.mmd`. OPEN: tests still import the old paths.
   **Opportunities are a folder (9 Dec, his order):** `engine/opportunities/` holds `BAOpportunity.py` (the interface over one
   `opportunities` row), `BAOpportunityLoader.py` (`load()` → one object per repository row, chosen by the `type` column) and one
   sub-folder per type: `crossexchange/BACrossExchangeOpportunity.py`, `triangular/BATriangularOpportunity.py`; both packages
   re-export their class, `opportunities/__init__.py` re-exports the four names. The only outside importer is
   `BAScheduler` (`from ..opportunities.BAOpportunityLoader import load`). No SQL moved: the repository read model
   (`BAOpportunitiesRepository.list_all/get`) still builds `markets`, `exchange_ids` and `market_ids`, and the engine object only
   reads them. `compileall` clean, no unresolved import in `engine/`. Answer to his question: there is no `Opportunity` ENTITY
   class — `entity/` has User, Exchange, Account, Pair/PairMarket, Token, Watch, TriangleWatch, Setting; an opportunity is a
   read-model dict plus this behaviour object, and every other table's row is an entity.
   **NEXT (agreed 9 Dec, his choice of option A — do it after the folder move): one object per opportunity, the two old entities
   die.** Today the same table has three shapes: `entity/BAWatchEntity.py` `Watch` (fields `id, user_id, pair_id, exchange_ids,
   min_gap_bps, enabled`; used only by `BAWatchlistRepository`), `entity/BATriangularEntity.py` `TriangleWatch` (used only by
   `BATriangularRepository`), the `BAOpportunitiesRepository` read-model dict, and the engine objects. After the step:
   1. `BACrossExchangeOpportunity` / `BATriangularOpportunity` ARE the row: they gain `from_row(row)` (the read model), the fields
      the API sends and `view()` — the payload the API returns, keeping today's JSON names exactly (`min_gap_bps`, `pair`,
      `exchange_ids`, `market_ids`, …), even though the column is `min_net_bps`.
   2. The two repositories stay SQL-only and never import `engine`: they return ROWS (dict read model), writes keep taking plain
      values; `BAOpportunitiesRepository` becomes the single read path for both types.
   3. `BAWatchlistService` / `BATriangularService` build the objects (`BACrossExchangeOpportunity.from_row(row)`) and return
      `view()`; controllers change only where they consume them; the collector keeps using `load()`.
   4. `entity/BAWatchEntity.py`, `entity/BATriangularEntity.py` and their `entity/__init__` exports are deleted
      (`entity/` then holds only real entities: User, Exchange, Account, Pair/PairMarket, Token, Setting).
   5. Diagrams `entity.mmd` + `engine.mmd`, this plan and the skill; tests in the closing pass (`test_units.py` touches both
      classes today). Risk to watch: repository→engine would be a layer cycle, so the object is built in the service/loader, never
      in the repository.

## 5. Settled points for this layer

- **DEX cycles:** the card does not exist as a feature (it only appears when two DEX markets are watched) and must
  not exist: the `cycles` payload and `service/cycles.py` are removed (step 8). In the backend a DEX market is served
  by its adapter and settings like any other market.
- **Events:** an event ends at the first cycle below the threshold; a gap that dips below the threshold and returns
  is two separate events.
- **Strings in code:** properties (`S.nav.dashboard`), so a typo fails at once.
- **Strings, no exception (his order of 9 Dec, supersedes step 3's "identifiers stay"):** every string lives in
  `backend/common/constants/BA<Type>Constants.py`, one class per file, read by property (`BAErrorsConstants.errors.auth.notLoggedIn`,
  `BAHttpConstants.http.GET`, `BASettingKeyConstants.settingKey.COLLECTOR_ENABLED`). That includes sentences, log lines, prints,
  settings texts, feed/websocket reasons, adapter messages, **route paths, dictionary keys, values that get compared, headers,
  formats, SQL, table/column names and one-character literals**. A literal outside that folder is a bug. Imports are descriptive
  (`from ..common.constants.BAErrorsConstants import BAErrorsConstants`), never a one-letter alias. Key paths keep the category
  prefix (`errors.…`, `settings.…`) because the API answer and the frontend parity check use them. Not in the files: the `.sql`
  migration files, docstrings, and values that come from the database or from an exchange.
- **Database-made messages:** constraint and trigger errors are mapped by constraint name to a key in the backend;
  texts inside SQL files stay as they are.
- **Language:** English only; the structure allows another language later.

## 6. Later (programme backlog)

- Reports from events, lot step and minimum order size, auto-trading layer (separate plan).
- Prediction model: only after enough `quote_history`; an earlier directional test showed no edge after fees.

## 7. Rules that stay

- Everything runs in containers; the real stack is touched only when you say so.
- No parallel pipelines: the collector, feeds, board and history are reused.
