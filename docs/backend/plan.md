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

- Backend is mostly modules of functions (`service/`, `repository/`, `controller/`). Classes today: `Collector`,
  `Scheduler`, `Registry`, `Limiter`, `Feeds`, `QuoteBoard`, the exchange adapters, entity dataclasses, `Triangular`
  (tracker).
- The scheduler's queue holds MARKETS (grouped per exchange for batch fetches, per pair otherwise), built from
  `quotes.watched_markets()` from the `watchlist` table (one row per user and pair, with an exchanges list).
- Gap maths is in three places: cross in `service/dashboard.py`, DEX cycles in `service/cycles.py`, triangles in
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
   accountCheck), read as properties (`T.errors.exchanges.exists`). `util/errors.py` holds the coded errors
   (`BadRequest` 400 / `NotFound` 404 / `Forbidden` 403 / `Upstream` 502 / `HttpError(status)`), subclasses of the
   builtins they were raised as; the API answer is `{detail: <text>, error: {key, params}}` and `controller/errors.py`
   maps them. **No exception** (his order): every raise, log line and `print`, every settings group/label/unit/help,
   the adapter and account-check messages, the feed-state reasons and the websocket close reasons come from the file.
   Identifiers stay in code because they are data, not sentences: SQL, table/column names, setting keys, stream
   topics, date formats, HTTP headers, and the parameter values that ARE field names (`what=` labels such as
   `market_symbol` now come from `errors.common.what.*`). `repository._util.need()` maps a table to its noun, so no
   caller passes one. `test_errors.py`: structure, coded answers, every `T.*` reference exists, no unused text,
   backend↔frontend key and placeholder parity, settings texts read from the file, and an AST check that no
   raise/log/print carries a sentence. Tests image rebuilt: 394 backend tests, 98 jsdom checks, 45 layout checks pass
   (e2e skipped: no password). The frontend and backend images were rebuilt too (0.18.0); his running stack keeps
   serving the previous ones until he recreates those containers.
7. **DONE (code):** `backend/engine/opportunities.py` holds `Opportunity` (`markets/evaluate/view/detect`), `CrossExchangeOpportunity`
   and `TriangularOpportunity`; `Scheduler.refresh()` loads the objects and dedups their markets (one fetch per market).
8. **DONE (code):** migration `0011_opportunities.sql` (opportunities + per-type children + events, existing watches copied);
   `repository/watchlist.py` now reads/writes the cross tables while keeping the old API fields; `service/cycles.py`, the
   dashboard `cycles` payload and the `cycles.*` settings are removed. `repository/opportunities.py` is the all-types read model.
9. **BACKEND DONE (code):** `triangular_opportunities` (three market ids, no start_asset), `repository/triangles.py`,
   `service/triangular.py` validation/history, the tracker scans exactly those three markets and starts at the quote asset
   of market 1; `TriangleNew` takes `market_ids`. Frontend card/subtab still to do.
10. **DONE (code):** event log written by `engine/events.detect` after every collector cycle (cross from the QuoteBoard,
    triangular from the tracker), `repository/events.py` opens/touches/closes rows, `/api/events` + `/api/events/seen`,
    and the Events view with the unread counter. No test run yet.
11. Backend part: class rework of the rest of the backend, in small steps.

## 5. Settled points for this layer

- **DEX cycles:** the card does not exist as a feature (it only appears when two DEX markets are watched) and must
  not exist: the `cycles` payload and `service/cycles.py` are removed (step 8). In the backend a DEX market is served
  by its adapter and settings like any other market.
- **Events:** an event ends at the first cycle below the threshold; a gap that dips below the threshold and returns
  is two separate events.
- **Strings in code:** properties (`S.nav.dashboard`), so a typo fails at once.
- **Backend texts, no exception:** every text lives in `backend/strings.py` and is read by property, including log
  lines, `print`s, settings texts, feed/websocket reasons and adapter messages. A raise, a log line or a print with a
  literal sentence is a bug that the tests catch. Identifiers (SQL, table/column names, setting keys, stream topics,
  date formats, HTTP headers) are data and stay in code.
- **Database-made messages:** constraint and trigger errors are mapped by constraint name to a key in the backend;
  texts inside SQL files stay as they are.
- **Language:** English only; the structure allows another language later.

## 6. Later (programme backlog)

- Reports from events, lot step and minimum order size, auto-trading layer (separate plan).
- Prediction model: only after enough `quote_history`; an earlier directional test showed no edge after fees.

## 7. Rules that stay

- Everything runs in containers; the real stack is touched only when you say so.
- No parallel pipelines: the collector, feeds, board and history are reused.
