# Reports with triangular arbitrage — implementation plan

One plan for this feature; `docs/backend/plan.md`, `docs/database/plan.md` and `docs/frontend/plan.md` link here when the
work lands. Read-only app: no orders.

**Status:** implemented (working tree, 15 Dec; no version bump, no image of the stack rebuilt). WP1–WP5 done: migration
`0016` proved on a scratch postgres (backfill 50, CHECKs, SET NULL, CASCADE); backend suite 377 passed / 23 skipped in
the rebuilt `basisarbitrager-tests:0.22.16` against `tests-db`; jsdom ALL OK (incl. new `tests/frontend/reports.test.mjs`);
layout 75 passed / 12 skipped (VIEWS now has `reports/1`); live e2e skipped (not run). Actual leg labels in reports come
from `market_leg`, so a CEX leg is stored as its `market_symbol` (`BTCUSDT`, `ETHBTC`, `ETHUSDT`), not `BTC/USDT`.
Decisions were locked 15 Dec (his answers, §1). The plan stays in the document so weaker subagents have a template.
subagent can execute ONE work package (§6) without guessing: every contract, name, SQL column, key and test assertion is
spelled out below. Read §0–§5 before starting any WP.

---

## 0. Ground rules for every subagent

1. Repo root `/home/luka/Nextcloud/trading-arb/`; all code is under `app/`. **Never run any git command** (not even
   `git status`/`git diff`) — he manages both repos himself. Edit files with `read_file` + `patch`/`write_file`.
2. **Nothing runs on the host** except static checks (`python3 -m compileall -q backend`, the scripts under
   `~/.hermes/skills/basisarbitrager/scripts/`). Tests/builds/containers run in docker exactly as given in §8. Never
   touch his running stack (`docker/` compose project `basisarbitrager`) or the real database.
3. **Backend has no string literals outside `common/constants/`**: every SQL text, table/column name, dict key read by
   string, route, pattern or sentence lives in `backend/common/constants/BA<Type>Constants.py` (one class per file, class
   named after the file), read by property. A test
   (`tests/backend/test_errors.py::test_no_string_literal_lives_outside_the_constants`) fails on any standalone string
   literal in `backend/`. Keywords in `dict(a=1)` calls (`dict(min_net_bps=...)`) and f-string format specs are fine;
   `row["min_net_bps"]` is NOT. A sentence with variables is ONE text with `{name}` placeholders.
4. **Frontend has no user-visible literal at a call site**: every text is a key in
   `frontend/js/common/literals/` (kind modules: `titles/`, `labels/`, `messages/`, `empty/`, `notes/`, `buttons/`,
   `placeholders/`; errors in `errors/ErrorsLiterals.js`), read as `S.<kind>.<screen>.<group>.<key>`.
   `tests/frontend/strings.test.mjs` fails on a missing reference AND on an unused key: **delete a key in the same step
   as its last reader**. `tests/frontend/literals.test.mjs` fails on px widths/hex colours/hand-built hrefs.
5. **Capitalisation is display only** (his order): the backend stores/returns raw names (`bybit`, `solana`,
   `USDT → BTC → ETH → USDT`); the UI applies `title()` / `polish()` / `kind()` / `marketType()` / `route()` from
   `frontend/js/common/format/index.js` when drawing. Never add a casing helper to the backend. If you import `title`
   into a file that already has a local `title` binding, import it as `title as titleCase` (a shadowed helper throws
   silently and jsdom stays green).
6. **This is not the class rework**: service/repository/controller modules stay function-only modules with module-alias
   imports (`from ..service import BAReportsService as service`). Do not introduce classes, do not rename files unless
   this plan says so.
7. **Do not widen scope**: only the files named in your WP, plus the imports/tests its change breaks. Do not touch
   unanswered items (the other plan docs' open work, stale `@pytest.mark.skip(STALE)` tests, version files, `.env`).
8. When done, report: files changed, exact checks/commands run and their exit/result lines, and anything you did NOT
   verify. Never report a test as passed without having read its output.

---

## 1. Locked decisions

His words, 15 Dec:

> "1. All opportunities yes 2. Default. 3. Report threshold should be loaded from opportunity configuration. 4. yes. 5. yes."

Decoded, binding:

- **D1 — Q1 "All opportunities yes".** A report scans ALL of the user's opportunities, cross and triangular, enabled or
  not (`load(user_id, enabled_only=False, type=...)` for both types), over the report's period.
- **D2 — Q2 "Default".** Triangular results are stored **one row per triangular OPPORTUNITY** (mirroring `report_pairs`:
  the watched unit); the loop directions are that row's `routes`. `triangles_checked` = triangular opportunities
  scanned; `triangles_found` = `report_triangles` rows (opportunities with at least one direction above its level).
- **D3 — Q3 "Report threshold should be loaded from opportunity configuration".** The report has **no threshold of its
  own**: every opportunity (cross AND triangular) is evaluated against its configured `opportunities.min_net_bps`
  (= the cross API's `min_gap_bps`). The level is frozen into each stored result row (new `min_net_bps` column on
  `report_pairs` and `report_triangles`). Consequences that are part of this decision:
  - `reports.min_net_bps` column is DROPPED by migration 0016, after backfilling old `report_pairs.min_net_bps` from it
    (old reports keep the threshold they were made with);
  - `BAReportsNewDto.min_net_bps`, `BAReportsService.create(..., min_net_bps)` and the controller's pass-through are
    removed; the Reports form loses its "Counts as arbitrage above (bps net)" field; the saved-reports list loses its
    report-level "Net above" column; the detail's "Threshold" stat is removed; error key `errors.reports.minNetBpsRange`
    is deleted backend + frontend;
  - the pair and triangle tables in the detail show each row's `min_net_bps` under the existing column title
    `S.titles.reports.col.netAbove` ("Net above");
  - hit comparison stays each type's own (do not unify): cross route net **>** level (`if not n or n[1] <= thr: continue`),
    triangular direction net **>=** level (`if net >= thr: run.hit(...)` — the tracker/history rule).
- **D4 — Q4 "yes".** A triangular leg's cost is the all-in cost **`costs.all_in_bps(m)`** (taker fee + DEX gas) — the
  same cost the live board puts on the edges (`BAMonitoringScheduler._board`) and cross reports/history use. Today's
  triangular history uses `fee_taker_bps` only (`BATriangularService.py:120`), so a DEX triangle's history disagrees
  with the live card; the shared helper fixes both. CEX values are unchanged (gas 0).
- **D5 — Q5 "yes".** Events need no code change (they already record and list both types, §2.3); only tests are added.

---

## 2. What exists today (verified against the tree)

### 2.1 Reports are cross-only and pair-shaped

- `backend/service/BAReportsService.py` (120 lines):
  - `GAP_FACTOR = 2.5` (line 26), `class _Run` (29–45: `hit(i, ts, net, tag, period_ms, limit_ms)`, `close()`, fields
    `hits, sum, max, first, last, longest_ms, windows`; windows are dicts `{start_ts, end_ts, max_net_bps, best_route}`).
  - `_analyse(w, markets, rows, thr, fallback_s, max_windows)` (48–80): builds `by_ts`/`tss` from `rows`
    (`pair_market_id`, `ts`, `bid`, `ask`, `price`), `period_ms = max(1000, median(diffs) else fallback_s*1000)`,
    `limit_ms = period_ms * GAP_FACTOR`, labels `f"{exchange} {market_type}"`, fees `costs.all_in_bps(m)`, per route
    `route_net(dict(row[a], fee_taker_bps=fee[a]), ...)`, `> thr`; returns `(pair_entry, len(tss))` or `(None, len(tss))`.
  - `_period(minutes, from_ts, to_ts, now_ms)` (83–91): retention cap + validation errors.
  - `create(user_id, name=None, minutes=None, from_ts=None, to_ts=None, min_net_bps=0.0)` (94–108): validates user and
    `min_net_bps` range, loads `load(user_id, enabled_only=False, type=BAVocabularyConstants.CROSS)`, builds `pairs`,
    raises `errors.reports.noQuotes` when no samples, saves via `repo.save(user_id, name, frm, to, min_net_bps, len(ws), samples, out)`.
  - `list_reports(user_id)`, `get(rid)`, `delete(rid)`.
- `backend/repository/BAReportsRepository.py` (48 lines): `list_all` (list with `pairs_found`), `get` (report row +
  `pairs` each with `routes` + `window_list`), `save` (one transaction: `reports` → `report_pairs` → `report_routes` →
  `report_windows`), `delete`. `_PAIR_COLS` = `BAFieldConstants.ID_PAIR_ID_PAIR_SAMPLES_HITS_MAX_NET_BPS_AVG_NET_BPS_FIRST_SEEN_LAST_SEEN_AVAILABLE_S_LONGEST_S_WINDOWS_BEST_ROUTE`.
- `backend/controller/BAReportsController.py`, `backend/dto/BAReportsNewDto.py` (`user_id, name, minutes, from_ts,
  to_ts, min_net_bps = 0`).
- Schema `data/migrations/postgres/0004_reports.sql`: `reports(id, user_id, name, period_from, period_to, min_net_bps,
  pairs_checked, samples, created_at)`, `report_pairs(id, report_id, pair_id nullable, pair, samples, hits, max_net_bps,
  avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route, UNIQUE(report_id, pair))`,
  `report_routes(id, report_pair_id, buy_label, sell_label, buy_fee_bps, sell_fee_bps, hits, max_net_bps, avg_net_bps,
  first_seen, last_seen, available_s, longest_s)`, `report_windows(id, report_pair_id, start_ts, end_ts, duration_s,
  max_net_bps, best_route)`.
- `backend/repository/BADatabaseRepository.py`: `TABLES` lists every table parents-first (backup/load/reset/cleanup use
  it); `report_pairs`, `report_routes` (`BAFieldConstants.REPORT_ROUTES`), `report_windows` are in it.
- `frontend/js/pages/reports/index.js` (121 lines): form (`period`, `days`, `threshold` NumberField, `name`,
  `generate`), `body = {user_id, minutes, min_net_bps}`, saved list columns (name, created, period, `netAbove` from
  `r.min_net_bps`, `pairsFound`, actions), `drawDetail` (sort select, pairs `DataTable`, StatsRow with
  `pairsWithArbitrage`/`samples`/`threshold`, `pairDetail()` with routes + windows tables), delete confirm using
  `r.pairs_found`.
- Tests: `tests/backend/test_reports.py` (numbers, threshold, period, windows cap, two directions, fees frozen,
  validation, API, snapshot), `tests/backend/test_dashboard_history_books.py:308-313` (gas in reports via
  `reports.create(..., min_net_bps=180)`), `tests/backend/test_app.py:116,120` (sweep), `tests/backend/test_database.py`
  (`full` fixture + round trip; some STALE skips), `tests/layout/conftest.py:40` (`REPORTS` stub is one dict without
  the found/checked fields) and `tests/layout/test_layout.py` `VIEWS` (`"reports"` only, no detail hash).

### 2.2 Triangular sources the report will reuse

- `backend/service/BATriangularService.py` `history(tid, minutes=1440, points=None, from_ts=None, to_ts=None)`
  (73–152): loads `ms = {id: quotes.get_market(id)}`, `start = market_assets(ms[w.market_1_id])[1]`,
  `names = {k: v for m in ms.values() for k, v in market_names(m).items()}`,
  `shape = [e for m in ms.values() for e in market_edges(dict(m, bid=1.0, ask=1.0), *market_assets(m))]`,
  `find_triangles(shape, start, settings.value(TRI_MAX_TRIANGLES))`; per direction per ts builds edges from
  bid/ask (`q[ASK]` for buy, `q[BID]` for sell, fallback `q[PRICE]`), `evaluate(path, compound=True).net_bps`;
  `_Run` streaks with `net >= w.min_net_bps` (today tag `BAPatternConstants.EMPTY`, fee `ms[..][FEE_TAKER_BPS] or 0.0`);
  payload `triangles` rows per direction `{path, key, legs, samples, hits, max_net_bps, avg_net_bps, first_seen,
  last_seen, available_s, longest_s, windows}` (windows capped at 10 there). It late-imports `GAP_FACTOR, _Run` from
  `BAReportsService` (line 79) because `BAReportsService` → `BADashboardService` → `BATriangularService` is a cycle.
- `backend/engine/monitoring/evaluation/` exports `evaluate`, `market_assets`, `market_edges`, `market_leg`,
  `market_names`; `BAEvaluationTriangleFinder` has `find_triangles`, `triangle_key`.
- `backend/repository/BAQuotesRepository.py`: `history_rows_between(market_ids, from_ts, to_ts)` returns dicts
  `{pair_market_id, ts, bid, ask, price}` oldest first (empty list on empty ids).
- `backend/engine/opportunity/BAOpportunityLoader.py`: `load(user_id=None, enabled_only=True, type=None)`; triangular
  opportunities carry `id, user_id, type, exchange_id, exchange, market_1_id..3, min_net_bps, enabled, created_at` and
  `.markets()` (three `quotes.get_market` dicts in picked order); cross opportunities carry `pair_id, pair, exchange_ids,
  min_net_bps` (`min_gap_bps` alias).
- `backend/service/BACostsService.py`: `all_in_bps(m)` (taker + DEX gas), `gas_bps(m)`.

### 2.3 Events already cover both types (verified; no code change)

- `backend/engine/monitoring/recording/BAOpportunityEventRecorder.py:20-21`: `detector = triangular if opportunity.type
  == BAVocabularyConstants.TRIANGULAR else cross`; `events.sync(opportunity.id, opportunity.user_id, opportunity.type,
  detector.hits(opportunity, now_ms), now_ms)`.
- `data/migrations/postgres/0011_opportunities.sql`: `CREATE TYPE opportunity_type AS ENUM ('cross','triangular')`
  (line 5), `opportunity_events.type opportunity_type NOT NULL` (35–55).
- `BAEventsRepository.list_all` (`SELECT_OPPORTUNITY_EVENTS_BY_USER`, `BASqlConstants.py:82`) filters by user and `seen`
  only; `BAEventsService` adds none.
- `BATriangularOpportunityDetector.hits` (69–73) returns `label` = scan path (built from `market_names`),
  `size_asset` = `start_label`. `frontend/js/pages/arbitrage/views/events/index.js:17,45` badges `triangular`.
- Missing: no test asserts a triangular (or cross) event row is written/listed; the only event test is the prune test
  `tests/backend/test_schema.py:243`.

---

## 3. Target behaviour and exact contracts

### 3.1 Report creation

`BAReportsService.create(user_id, name=None, minutes=None, from_ts=None, to_ts=None)`:

1. validate user (`errors.reports.userNotFound`), period (`_period`, unchanged), name (`v.text` + default name);
2. `interval = settings.value(COLLECTOR_INTERVAL_S)`, `max_windows = settings.value(REPORTS_MAX_WINDOWS)`;
3. cross loop unchanged in shape, but `_analyse` uses `w.min_net_bps` as its threshold and puts `min_net_bps=w.min_net_bps`
   into the pair entry; `pairs_checked = len(ws)`;
4. triangular loop: `tws = load(user_id, enabled_only=False, type=TRIANGULAR)`; for each `w`:
   `ms = {m[BAFieldConstants.ID]: m for m in w.markets()}`;
   `entry, n = _analyse_triangle(w, ms, quotes.history_rows_between(list(ms), frm, to), interval, max_windows)` when
   `ms` is not empty else `(None, 0)`; `samples += n`; append `entry` when present; `triangles_checked = len(tws)`;
5. `samples` stays ONE total over both types (each opportunity contributes the number of distinct timestamps in its
   markets' rows, exactly as a cross pair does today);
6. `if not samples: raise BABadRequestError(BAErrorsConstants.errors.reports.noQuotes, days=...)` — fires only when
   NEITHER type has a row in the period (a user watching only triangles can create a report);
7. `repo.save(user_id, name, frm, to, len(ws), len(tws), samples, out, tris)` and return `repo.get(rid)`.

### 3.2 Shared triangular analysis (`analyse_triangle`)

Lives in `backend/service/BAReportsService.py`, next to `_analyse` (it uses the same `_Run`/`GAP_FACTOR`;
`BATriangularService.history` keeps its late import and imports this function from here — do NOT add a top-level import
there, the module cycle exists).

```python
def analyse_triangle(w, ms, rows, fallback_s):
    """Every direction of one triangular opportunity over stored quote_history rows (pure computation, no SQL).
    w = the BATriangularOpportunity (threshold w.min_net_bps); ms = {market_id: market dict};
    rows = [{pair_market_id, ts, bid, ask, price}]; costs are all-in (fee + gas).
    -> None when there are no rows or no triangle; else a dict:
       TSS (sorted timestamps), BY_TS ({ts: {market_id: row}}), PERIOD_MS, LIMIT_MS, NAMES (asset key -> symbol),
       LEGS ([market_leg] in market_1..3 picked order), AGG (closed _Run of the opportunity), DIRECTIONS [...]:
       each {KEY (triangle_key), PATH (asset cycle e.g. 'USDT → BTC → ETH → USDT'), LEGS ([market_leg] in path order),
             SIDES ([edge.side] buy|sell), FEES ([all-in bps]),
             SERIES ([net_bps or None] per TSS), RUN (closed _Run, hits at net >= w.min_net_bps, tag = PATH),
             BEST (max net over priced samples, may be None), TOTAL (sum net), N (priced count)}."""
```

Rules inside (copy the existing `history()` arithmetic, with D4's fee fix):

- `by_ts`/`tss` built from `rows` exactly like `history()` lines 99–101; return `None` if `tss` empty.
- `start = market_assets(ms[w.market_1_id])[1] if w.market_1_id in ms else None`;
  `names = {k: v for m in ms.values() for k, v in market_names(m).items()}`;
  `shape = [e for m in ms.values() for e in market_edges(dict(m, bid=1.0, ask=1.0), *market_assets(m))]`;
  `tris = find_triangles(shape, start, settings.value(BASettingKeyConstants.TRI_MAX_TRIANGLES))`; return `None` if `not tris`.
- `period_ms = max(1000.0, statistics.median(diffs) if diffs else fallback_s * 1000)`; `limit_ms = period_ms * GAP_FACTOR`.
- `fee = {mid: costs.all_in_bps(m) for mid, m in ms.items()}`.
- Per `t` in `tris`: `key = triangle_key(t)`; `path = BAPatternConstants.ARROW.join([names.get(t[0].from_asset,
  t[0].from_asset)] + [names.get(e.to_asset, e.to_asset) for e in t])`; loop `i, ts` over `tss`: for each edge `e` of
  `t` take `q = by_ts[ts].get(e.market_id)`; `price = (q[ASK] if e.side == BUY else q[BID]) or q[PRICE] if q else None`;
  if any leg misses a price → `series.append(None)`; else append `net = evaluate(edges, compound=True).net_bps` where
  each edge is `e._replace(rate=1/price if e.side == BUY else price, fee_bps=fee[e.market_id], gas_bps=0.0, ts=ts)`;
  update `n, total, best`; `if net >= w.min_net_bps: run.hit(i, ts, net, path, period_ms, limit_ms)`; after the loop
  `run.close()`.
- Aggregate: per `i, ts` pick the best direction with `net is not None and net >= w.min_net_bps`, call
  `agg.hit(i, ts, best_net, best_path, period_ms, limit_ms)`; `agg.close()` after the loop. (Mirror of the cross pair
  aggregate in `_analyse`: one hit per timestamp when ANY direction is above, with the best direction's net and path.)
- `LEGS` at the top = `[market_leg(ms[i]) for i in (w.market_1_id, w.market_2_id, w.market_3_id) if i in ms]`.

### 3.3 The report entry for one triangular opportunity (`_analyse_triangle`)

`_analyse_triangle(w, ms, rows, fallback_s, max_windows)` (module-level, in `BAReportsService`) calls
`analyse_triangle`, builds the aggregate and returns `(entry | None, samples)`:

- `if not a: return None, 0`; `samples = len(a[TSS])`; `if not a[AGG].hits: return None, samples` (`agg` is already closed).
- `sec = lambda x: round(x / 1000, 1)`.
- `routes` = for each direction `d` with `d[RUN].hits > 0`:
  `dict(path=d[PATH], legs=[dict(label=lab, side=sd, fee_bps=round(fx, 3)) for lab, sd, fx in
  zip(d[LEGS], d[SIDES], d[FEES])], hits=r.hits, max_net_bps=round(r.max, 2), avg_net_bps=round(r.sum / r.hits, 2),
  first_seen=r.first, last_seen=r.last, available_s=sec(r.hits * period_ms), longest_s=sec(r.longest_ms))` — max/avg
  are over the HIT samples (the cross report rule; the History view keeps its all-samples `best`/`total/n`, unchanged).
  Sorted by `-max_net_bps`.
- `top = sorted(agg.windows, key=lambda x: -(x[END_TS] - x[START_TS]))[:max_windows]`.
- entry: `dict(opportunity_id=w.id, exchange=w.exchange, legs=a[LEGS], min_net_bps=w.min_net_bps, samples=samples,
  hits=agg.hits, max_net_bps=round(agg.max, 2), avg_net_bps=round(agg.sum / agg.hits, 2), first_seen=agg.first,
  last_seen=agg.last, available_s=sec(agg.hits * period_ms), longest_s=sec(agg.longest_ms),
  windows=len(agg.windows), best_route=max(agg.windows, key=lambda x: x[MAX_NET_BPS])[BEST_ROUTE], routes=routes,
  window_list=[dict(x, max_net_bps=round(x[MAX_NET_BPS], 2), duration_s=sec(x[END_TS] - x[START_TS] + period_ms))
  for x in sorted(top, key=lambda x: x[START_TS])])` (each `x` is `{start_ts, end_ts, max_net_bps, best_route}`).

### 3.4 `BATriangularService.history` after the change

Replace the analysis block (current lines 88–138) with a call to `analyse_triangle(w, ms, rows, 5.0)` (late import inside
`history()`), keeping the surrounding payload identical:

- `if not a: return out` (instead of `if not tss or not tris: return out`); `tss = a[TSS]`, `by_ts = a[BY_TS]`,
  `period_ms = a[PERIOD_MS]`.
- direction rows in `out[TRIANGLES]`: for each `d` with `d[N] > 0`: `dict(path=d[PATH], key=d[KEY], legs=d[LEGS],
  samples=d[N], hits=d[RUN].hits, max_net_bps=round(d[BEST], 2), avg_net_bps=round(d[TOTAL] / d[N], 2),
  first_seen=d[RUN].first, last_seen=d[RUN].last, available_s=sec(d[RUN].hits * period_ms),
  longest_s=sec(d[RUN].longest_ms), windows=[dict(start_ts=x[START_TS], end_ts=x[END_TS],
  max_net_bps=round(x[MAX_NET_BPS], 2), duration_s=sec(x[END_TS] - x[START_TS] + period_ms))
  for x in sorted(top10_by_duration, key=lambda x: x[START_TS])])` — still top 10 by duration, still sorted by
  `start_ts`, window row keys unchanged (no `best_route` key in the history payload). Sorted by `-max_net_bps`, capped
  at `TRI_MAX_ROWS` (unchanged).
- `series = {d[PATH]: d[SERIES] for d in a[DIRECTIONS]}`; rest of `history()` (downsample, prices, routes, best, stats)
  unchanged.
- Behaviour change: only D4 (all-in fees; for a CEX leg identical) and the period fallback `5.0`.
- Remove imports that become unused (`statistics`, `evaluate`/`market_assets`/`market_edges`/`market_names` if no longer
  used, `find_triangles`/`triangle_key`); keep `market_leg` (prices keys) and `settings`.

### 3.5 API shape

`POST /api/reports` body: `{user_id, name?, minutes? | from_ts+to_ts}` — **no `min_net_bps`** (pydantic ignores an extra
field; validation error `errors.reports.minNetBpsRange` is gone).

`GET /api/reports` list rows: report columns (`id, user_id, name, period_from, period_to, pairs_checked,
triangles_checked, samples, created_at`) + `pairs_found` (count `report_pairs`) + `triangles_found` (count
`report_triangles`). No `min_net_bps` on the report row.

`GET /api/reports/{id}` and the POST answer (same object):

```
{ id, user_id, name, period_from, period_to, pairs_checked, triangles_checked, samples, created_at,
  pairs: [ { id, pair_id, pair, min_net_bps, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen,
             available_s, longest_s, windows, best_route,
             routes: [ { buy_label, sell_label, buy_fee_bps, sell_fee_bps, hits, max_net_bps, avg_net_bps,
                         first_seen, last_seen, available_s, longest_s } ],
             window_list: [ { start_ts, end_ts, duration_s, max_net_bps, best_route } ] } ],
  triangles: [ { id, opportunity_id, exchange, legs: [label1, label2, label3], min_net_bps, samples, hits,
                 max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route,
                 routes: [ { path, legs: [ {label, side, fee_bps} x3 ], hits, max_net_bps, avg_net_bps,
                             first_seen, last_seen, available_s, longest_s } ],
                 window_list: [ { start_ts, end_ts, duration_s, max_net_bps, best_route } ] } ] }
```

Stored text is raw (`bybit`, `SOL/USDC`, `USDT → BTC → ETH → USDT`); the frontend polishes it.

---

## 4. Data — migration `0016_report_triangles.sql`

New file `data/migrations/postgres/0016_report_triangles.sql` (never edit an applied migration). Proposed DDL:

```sql
-- BasisArbitrager PostgreSQL migration 0016 (reports include triangular arbitrage).
-- The report loses its own threshold: every opportunity is scanned at its configured level, frozen per result row.
-- Triangular results: one report_triangles row per triangular opportunity, its loop directions as routes, its windows below.

CREATE TABLE report_triangles(
  id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  report_id BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
  opportunity_id BIGINT REFERENCES opportunities(id) ON DELETE SET NULL,
  exchange TEXT NOT NULL,
  leg_1 TEXT NOT NULL,
  leg_2 TEXT NOT NULL,
  leg_3 TEXT NOT NULL,
  min_net_bps DOUBLE PRECISION NOT NULL,
  samples BIGINT NOT NULL CHECK(samples >= 0),
  hits BIGINT NOT NULL CHECK(hits > 0),
  max_net_bps DOUBLE PRECISION NOT NULL,
  avg_net_bps DOUBLE PRECISION NOT NULL,
  first_seen BIGINT NOT NULL,
  last_seen BIGINT NOT NULL,
  available_s DOUBLE PRECISION NOT NULL CHECK(available_s >= 0),
  longest_s DOUBLE PRECISION NOT NULL CHECK(longest_s >= 0),
  windows BIGINT NOT NULL CHECK(windows > 0),
  best_route TEXT NOT NULL);
CREATE INDEX ix_report_triangles_report ON report_triangles(report_id);
CREATE INDEX ix_report_triangles_opportunity ON report_triangles(opportunity_id);

CREATE TABLE report_triangle_routes(
  id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  report_triangle_id BIGINT NOT NULL REFERENCES report_triangles(id) ON DELETE CASCADE,
  path TEXT NOT NULL,
  leg_1_label TEXT NOT NULL,
  leg_1_side TEXT NOT NULL CHECK(leg_1_side IN ('buy','sell')),
  leg_1_fee_bps DOUBLE PRECISION NOT NULL,
  leg_2_label TEXT NOT NULL,
  leg_2_side TEXT NOT NULL CHECK(leg_2_side IN ('buy','sell')),
  leg_2_fee_bps DOUBLE PRECISION NOT NULL,
  leg_3_label TEXT NOT NULL,
  leg_3_side TEXT NOT NULL CHECK(leg_3_side IN ('buy','sell')),
  leg_3_fee_bps DOUBLE PRECISION NOT NULL,
  hits BIGINT NOT NULL CHECK(hits > 0),
  max_net_bps DOUBLE PRECISION NOT NULL,
  avg_net_bps DOUBLE PRECISION NOT NULL,
  first_seen BIGINT NOT NULL,
  last_seen BIGINT NOT NULL,
  available_s DOUBLE PRECISION NOT NULL CHECK(available_s >= 0),
  longest_s DOUBLE PRECISION NOT NULL CHECK(longest_s >= 0),
  UNIQUE(report_triangle_id, path));

CREATE TABLE report_triangle_windows(
  id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  report_triangle_id BIGINT NOT NULL REFERENCES report_triangles(id) ON DELETE CASCADE,
  start_ts BIGINT NOT NULL,
  end_ts BIGINT NOT NULL,
  duration_s DOUBLE PRECISION NOT NULL CHECK(duration_s >= 0),
  max_net_bps DOUBLE PRECISION NOT NULL,
  best_route TEXT NOT NULL,
  CHECK(end_ts >= start_ts));
CREATE INDEX ix_report_triangle_windows_triangle ON report_triangle_windows(report_triangle_id, start_ts);

ALTER TABLE report_pairs ADD COLUMN min_net_bps DOUBLE PRECISION NOT NULL DEFAULT 0;
UPDATE report_pairs p SET min_net_bps = r.min_net_bps FROM reports r WHERE r.id = p.report_id;
ALTER TABLE reports DROP COLUMN min_net_bps;
ALTER TABLE reports ADD COLUMN triangles_checked BIGINT NOT NULL DEFAULT 0;
```

Column notes (for his column-by-column review):

- `report_triangles`: one row per triangular opportunity with at least one direction above the level; `leg_1..3` =
  the three market labels in picked order; `best_route` = path of the best direction; `min_net_bps` = the level frozen
  from `opportunities.min_net_bps`; no `user_id` on children (owner stays on `reports`).
- `report_triangle_routes`: one row per loop direction with `hits > 0`; `leg_k_label/side/fee_bps` follow the path
  order; `side` is `buy`/`sell` of the market's base; `fee_bps` is the all-in cost frozen at report time;
  `UNIQUE(report_triangle_id, path)`; `report_triangle_id` leads the unique key (no separate index needed).
- `report_triangle_windows`: mirror of `report_windows`, keyed to the opportunity row; `best_route` = direction path
  that was best in the window; `(report_triangle_id, start_ts)` indexed (FK + query order).
- `report_pairs.min_net_bps` keeps `DEFAULT 0` so old inserts that omit it (`tests/backend/test_schema.py:201`) still
  work; the backfill runs BEFORE `reports.min_net_bps` is dropped; old reports therefore keep their threshold.
- Indexes follow the 0015 rule (every FK column indexed unless it leads a PK/unique): `report_triangles.report_id`,
  `report_triangles.opportunity_id`, the two composite indexes above.

Also update `BADatabaseRepository.TABLES` (parents first) — after `report_windows` add:
`TABLE_REPORT_TRIANGLES, TABLE_REPORT_TRIANGLE_ROUTES, TABLE_REPORT_TRIANGLE_WINDOWS` with new
`BADatabaseConstants` entries `TABLE_REPORT_TRIANGLES = 'report_triangles'`,
`TABLE_REPORT_TRIANGLE_ROUTES = 'report_triangle_routes'`,
`TABLE_REPORT_TRIANGLE_WINDOWS = 'report_triangle_windows'`.
Backup, load, reset and cleanup counts follow `TABLES` automatically; no PK-map entries needed (id default).

---

## 5. Files and exact edits

### 5.1 Backend

**`backend/common/constants/BAFieldConstants.py`** — add (grep first, none of these exist today):

```
TSS = 'tss'; BY_TS = 'by_ts'; PERIOD_MS = 'period_ms'; LIMIT_MS = 'limit_ms'; NAMES = 'names'
DIRECTIONS = 'directions'; SIDES = 'sides'; FEES = 'fees'; SERIES = 'series'; RUN = 'run'; TOTAL = 'total'; AGG = 'agg'
SIDE = 'side'; LEG_FEE_BPS = 'fee_bps'
LEG_1 = 'leg_1'; LEG_2 = 'leg_2'; LEG_3 = 'leg_3'
LEG_1_LABEL = 'leg_1_label'; LEG_1_SIDE = 'leg_1_side'; LEG_1_FEE_BPS = 'leg_1_fee_bps'
LEG_2_LABEL = 'leg_2_label'; LEG_2_SIDE = 'leg_2_side'; LEG_2_FEE_BPS = 'leg_2_fee_bps'
LEG_3_LABEL = 'leg_3_label'; LEG_3_SIDE = 'leg_3_side'; LEG_3_FEE_BPS = 'leg_3_fee_bps'
```

Existing names reused: `KEY, PATH, LEGS, BEST, N, ID, OPPORTUNITY_ID, EXCHANGE, MIN_NET_BPS, SAMPLES, HITS,
MAX_NET_BPS, AVG_NET_BPS, FIRST_SEEN, LAST_SEEN, AVAILABLE_S, LONGEST_S, WINDOWS, BEST_ROUTE, ROUTES, WINDOW_LIST,
LABEL, START_TS, END_TS, DURATION_S, PAIR, PAIR_ID, DELETED`.
Update `ID_PAIR_ID_PAIR_SAMPLES_HITS_...` value to insert `min_net_bps` after `pair`:
`'id, pair_id, pair, min_net_bps, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s,
longest_s, windows, best_route'`.

**`backend/common/constants/BASqlConstants.py`** — edit/add:

- `INSERT_REPORTS = 'INSERT INTO reports(user_id, name, period_from, period_to, pairs_checked, triangles_checked, samples, created_at) VALUES(?,?,?,?,?,?,?,?)'`
- `INSERT_REPORT_PAIRS` gains `min_net_bps` after `pair` (14 `?`: `report_id, pair_id, pair, min_net_bps, samples, hits,
  max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route`).
- `INSERT_REPORT_TRIANGLES`: columns `report_id, opportunity_id, exchange, leg_1, leg_2, leg_3, min_net_bps, samples,
  hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route` — 17 `?`.
- `INSERT_REPORT_TRIANGLE_ROUTES`: `report_triangle_id, path, leg_1_label, leg_1_side, leg_1_fee_bps, leg_2_label,
  leg_2_side, leg_2_fee_bps, leg_3_label, leg_3_side, leg_3_fee_bps, hits, max_net_bps, avg_net_bps, first_seen,
  last_seen, available_s, longest_s` — 18 `?`.
- `INSERT_REPORT_TRIANGLE_WINDOWS`: `report_triangle_id, start_ts, end_ts, duration_s, max_net_bps, best_route` — 6 `?`.
- `SELECT_REPORT_TRIANGLES = 'SELECT * FROM report_triangles WHERE report_id=? ORDER BY id'`
- `SELECT_REPORT_TRIANGLE_ROUTES = 'SELECT path, leg_1_label, leg_1_side, leg_1_fee_bps, leg_2_label, leg_2_side,
  leg_2_fee_bps, leg_3_label, leg_3_side, leg_3_fee_bps, hits, max_net_bps, avg_net_bps, first_seen, last_seen,
  available_s, longest_s FROM report_triangle_routes WHERE report_triangle_id=? ORDER BY max_net_bps DESC, id'`
- `SELECT_REPORT_TRIANGLE_WINDOWS = 'SELECT start_ts, end_ts, duration_s, max_net_bps, best_route FROM
  report_triangle_windows WHERE report_triangle_id=? ORDER BY start_ts'`
- `SELECT_REPORTS_WITH_COUNT`: add `, (SELECT COUNT(*) FROM report_triangles t WHERE t.report_id=r.id) AS
  triangles_found` beside `pairs_found` (same pattern).
- leave `SELECT_REPORT_PAIRS_BY_USER_COUNT` as it is (unused).

**`backend/common/constants/BADatabaseConstants.py`** — three table names above.

**`backend/repository/BAReportsRepository.py`**:

- `save(user_id, name, period_from, period_to, pairs_checked, triangles_checked, samples, pairs, triangles)` same
  transaction; pairs insert reads `p[MIN_NET_BPS]`; after the pairs loop write triangles:
  `tid = c.execute(INSERT_REPORT_TRIANGLES, (rid, t[OPPORTUNITY_ID], t[EXCHANGE], t[LEGS][0], t[LEGS][1], t[LEGS][2],
  t[MIN_NET_BPS], t[SAMPLES], t[HITS], t[MAX_NET_BPS], t[AVG_NET_BPS], t[FIRST_SEEN], t[LAST_SEEN], t[AVAILABLE_S],
  t[LONGEST_S], t[WINDOWS], t[BEST_ROUTE])).lastrowid`; per route `r` with `legs = r[LEGS]`:
  `(tid, r[PATH], legs[0][LABEL], legs[0][SIDE], legs[0][LEG_FEE_BPS], legs[1]..., legs[2]..., r[HITS], r[MAX_NET_BPS],
  r[AVG_NET_BPS], r[FIRST_SEEN], r[LAST_SEEN], r[AVAILABLE_S], r[LONGEST_S])`; per window `w`:
  `(tid, w[START_TS], w[END_TS], w[DURATION_S], w[MAX_NET_BPS], w[BEST_ROUTE])`.
- `get(rid)`: pairs as today; then `triangles`: for each `dict(c.execute(SELECT_REPORT_TRIANGLES, (rid,)))` row:
  `t[LEGS] = [t.pop(LEG_1), t.pop(LEG_2), t.pop(LEG_3)]`; `t[ROUTES]` = each route row converted by a helper
  `_triangle_route(x)` that pops the 3×3 leg columns into `x[LEGS] = [dict(label=..., side=..., fee_bps=...) x3]` (use a
  module constant tuple of the nine field constants, not string literals); `t[WINDOW_LIST] = [dict(w) for w in ...]`;
  return `dict(r) | {BADatabaseConstants.TABLE_PAIRS: pairs, BAFieldConstants.TRIANGLES: triangles}`.
  `list_all` unchanged in code (the SQL adds `triangles_found`).
- Docstring: new table names.

**`backend/service/BAReportsService.py`**:

- imports: add `evaluate, market_assets, market_edges, market_leg, market_names` from
  `..engine.monitoring.evaluation`; `find_triangles, triangle_key` from
  `..engine.monitoring.evaluation.BAEvaluationTriangleFinder`.
- `_analyse(w, markets, rows, fallback_s, max_windows)`: `thr = w.min_net_bps` inside; add `min_net_bps=w.min_net_bps`
  to the returned dict. Keep every other line.
- add `analyse_triangle(w, ms, rows, fallback_s)` (§3.2) and `_analyse_triangle(w, ms, rows, fallback_s, max_windows)`
  (§3.3).
- `create(user_id, name=None, minutes=None, from_ts=None, to_ts=None)`: remove the `min_net_bps` validation + parameter;
  cross loop + triangular loop; `samples` total; `noQuotes` check; `repo.save(user_id, name, frm, to, len(ws), len(tw),
  samples, out, tris)`. Update the module/`create` docstring (both types, each at its configured level).
- `list_reports`, `get`, `delete` unchanged.

**`backend/service/BATriangularService.py`** — `history()` per §3.4 (late import of `analyse_triangle`; drop the old
`GAP_FACTOR, _Run` import; remove imports that become unused). No other function changes.

**`backend/dto/BAReportsNewDto.py`**: remove `min_net_bps: float = 0`.
**`backend/controller/BAReportsController.py`**: `service.create(allowed(...), b.name, b.minutes, b.from_ts, b.to_ts)`.

**`backend/common/constants/BAErrorsConstants.py`**: delete `"minNetBpsRange"` under `"reports"`. Update the
`"noQuotes"` sentence in the same pass to say opportunities instead of watchlist — text only, placeholders unchanged —
and mirror it in `frontend/js/common/literals/errors/ErrorsLiterals.js`.

**`backend/repository/BADatabaseRepository.py`**: add the three tables to `TABLES`.

### 5.2 Frontend — `frontend/js/pages/reports/index.js` + literals

Use display helpers (`title`, `polish`) on server-built labels; check the file has no local `title` binding (it does
not today) before importing `title`.

- Form: remove `threshold` field and its `body.min_net_bps`; body `{user_id: session.activeId, minutes}` (+ name).
- Saved list: drop the `netAbove` column (report-level); keep `pairsFound`; add
  `{label: S.titles.reports.col.trianglesFound, render: r => fill(S.labels.common.unit.ratio, {a: r.triangles_found,
  b: r.triangles_checked})}`.
- Delete confirm: pass `{name: r.name, pairs: r.pairs_found, triangles: r.triangles_found}` and update the text (below).
- Detail:
  - `const key = sortField.value; const pairs = [...(open.pairs ?? [])].sort(...)` as today;
    `const triangles = [...(open.triangles ?? [])].sort(...)`; `key === 'pair'` compares `a.legs.join(' ')` for triangles,
    numeric keys direct.
  - StatsRow: `pairsWithArbitrage` (`fill(pairsOf, {total, checked: open.pairs_checked})`), new
    `trianglesWithArbitrage` (`fill(pairsOf, {total: triTotal, checked: open.triangles_checked})`), `samples`.
    Remove the `threshold` stat.
  - Pairs table: add a `netAbove` column showing `fill(S.labels.common.unit.bps, {value: fmt(p.min_net_bps)})`.
  - New triangle section after the pairs table: `h('h3', {text: S.titles.reports.title.triangles})` + `DataTable`
    with columns: exchange (`title(p.exchange)`), legs (`p.legs.join(IconLiterals.SEPARATOR)` — import
    `IconLiterals` like the triangular history view), `netAbove` (`p.min_net_bps`), hits, largest net, average net,
    available, longest streak, windows, first→last seen (reuse the range fill), best route (`polish(p.best_route)`),
    Details/Hide button toggling `openTriangle`.
  - `triangleDetail()` mirrors `pairDetail()`: `Card({title: p.legs.join(IconLiterals.SEPARATOR), meta: windows
    message, class: 'card--inner'}, h('h3', {text: S.titles.reports.title.routes}), routesTable, h('h3', {text:
    S.titles.reports.title.whenAvailable}), windowsTable)`:
    - routes table: path (`polish(r.path)`), legs (`r.legs.map(l => ...).join(IconLiterals.SEPARATOR)` where each leg
      is `${l.label} ${title(l.side)} ${fill(S.labels.common.unit.bps, {value: fmt(l.fee_bps, 1)})}`), hits, largest
      net, average net, available, longest streak.
    - windows table: from, to, lasted (`fmtDur(w.duration_s)`), largest net, path (`polish(w.best_route)`).
  - Remember `openTriangle` state reset on `openReport` and when the report closes.

Literals (add exact keys; remove the unused ones or `strings.test.mjs` fails):

- `TitlesLiterals.titles.reports.title.triangles = 'Triangles'`; `...col.trianglesFound = 'Triangles found'`;
  `...col.path = 'Path'`; `...col.legs = 'Legs'` (keep `col.netAbove` — now the per-row column). Exchange header:
  reuse `S.labels.common.label.exchange`.
- `LabelsLiterals.labels.reports.stat.trianglesWithArbitrage = 'Triangles with arbitrage'`; **remove**
  `labels.reports.label.threshold` and `labels.reports.stat.threshold`.
- `MessagesLiterals.messages.reports.msg`: **remove** `bpsNet`; update `confirm.deleteReport` to
  `'Delete report "{name}"?\n\nThis also deletes its {pairs} pair summaries and {triangles} triangle summaries with
  their routes and availability windows. This cannot be undone.'` (placeholders `{name}`, `{pairs}`, `{triangles}`).
- `NotesLiterals.notes.reports.note.newReport` and `note.detail`: update wording to both opportunity types and "each
  opportunity's own configured level" (no threshold mentioned); placeholders unchanged (none).
- `EmptyLiterals.empty.reports.empty`: add
  `triangles: "No triangular arbitrage above the opportunity's level in this period."`
- `ErrorsLiterals.errors.reports`: **remove** `minNetBpsRange`; update `noQuotes` text to the backend's.

### 5.3 Diagrams / docs (WP5)

- `docs/database/diagrams/reports.mmd`: `reports` loses `min_net_bps`, gains `triangles_checked`; `report_pairs` gains
  `min_net_bps`; add `report_triangles`, `report_triangle_routes`, `report_triangle_windows` entities and relations
  (`reports ||--o{ report_triangles : "report_id — CASCADE"`, `opportunities ||--o{ report_triangles :
  "opportunity_id — SET NULL"`, `report_triangles ||--o{ report_triangle_routes`,
  `report_triangles ||--o{ report_triangle_windows`).
- `docs/database/plan.md`: migration table row `0016_report_triangles`; §3 current tables updated.
- `docs/backend/diagrams/service/service.mmd`: `BAReportsService` line mentions `analyse_triangle · _analyse_triangle`;
  `docs/backend/diagrams/repository/repository.mmd`: `T_REP` lists the three new tables.
- `docs/frontend/diagrams/pages/reports/reports.mmd`: new payload (`{user_id, minutes, name}`), both types scanned,
  `report_triangles` tables, triangle detail (routes + windows).
- `docs/backend/plan.md` §4 / `docs/frontend/plan.md` / `docs/database/plan.md`: note the feature is built (short line;
  do not rewrite the plans).
- Skill references: `~/.hermes/skills/basisarbitrager/references/backend-api.md` (reports API shape + threshold rule),
  `references/db-schema.md` (new tables), `references/frontend.md` if the reports page is described there.

---

## 6. Work packages (one subagent each, in this order)

### WP1 — Migration + database docs

**Goal:** the 0016 migration exists, is proven on a scratch postgres, and the database plan/diagram know it.
**Files:** `data/migrations/postgres/0016_report_triangles.sql` (new; §4 DDL), `docs/database/plan.md`,
`docs/database/diagrams/reports.mmd`.
**Do not:** touch backend/frontend code, apply it to the real DB, run git.

**Acceptance (exact checks):**
1. Scratch postgres (containers only; never the stack):
   ```bash
   cd /home/luka/Nextcloud/trading-arb/docker/test && docker compose up -d --wait tests-db
   docker ps --format '{{.Names}}' | grep tests-db          # take the container name (project basisarbitrager-test)
   docker cp ../../app/data/migrations/postgres <container>:/tmp/migrations
   docker exec <container> sh -c '
     export PATH="$(ls -d /usr/lib/postgresql/*/bin | tail -n 1):$PATH"
     psql -h /run/basisarbitrager-db -U basisarbitrager -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS mig_check" -c "CREATE DATABASE mig_check"
     for f in /tmp/migrations/000*.sql; do case "$f" in *0016*) break;; esac; psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -v ON_ERROR_STOP=1 -1 -q -f "$f" || exit 1; done
     psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -v ON_ERROR_STOP=1 -c "
       INSERT INTO users(username, created_at) VALUES (\x27u\x27,1);
       INSERT INTO reports(user_id,name,period_from,period_to,min_net_bps,pairs_checked,samples,created_at) VALUES (1,\x27old\x27,1,2,50,1,1,1);
       INSERT INTO report_pairs(report_id,pair_id,pair,samples,hits,max_net_bps,avg_net_bps,first_seen,last_seen,available_s,longest_s,windows,best_route) VALUES (1,NULL,\x27BTC/USDT\x27,1,1,1,1,1,1,1,1,1,\x27r\x27);"
     psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -v ON_ERROR_STOP=1 -1 -q -f /tmp/migrations/0016_report_triangles.sql
     psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -tAc "SELECT min_net_bps FROM report_pairs"            # -> 50
     psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -tAc "SELECT triangles_checked FROM reports"           # -> 0
     psql -h /run/basisarbitrager-db -U basisarbitrager -d mig_check -tAc "SELECT count(*) FROM information_schema.columns WHERE table_name=\x27reports\x27 AND column_name=\x27min_net_bps\x27"   # -> 0
   '
   ```
   Then test on the same DB: insert one `report_triangles` row + route + window (happy), a route with `leg_1_side='x'`
   fails (CHECK), a window with `end_ts < start_ts` fails, `DELETE FROM reports` cascades to all three tables, `DELETE
   FROM opportunities` with an `opportunity_id` set leaves the triangle row with `opportunity_id IS NULL` (create an
   opportunity row first to reference). Print the results. Leave `tests-db` running or stop it with
   `docker compose stop tests-db`.
2. `docs/database/plan.md`: add `0016_report_triangles` to §5, the new tables + `reports`/`report_pairs` changes to §3.
3. `docs/database/diagrams/reports.mmd` updated (§5.3) and still starts with `erDiagram`.

### WP2 — Backend: shared analysis, history refactor, reports service/repo/API

**Goal:** §3.1–§3.5 and §5.1 implemented.
**Files:** the backend files listed in §5.1 (`BAFieldConstants`, `BASqlConstants`, `BADatabaseConstants`,
`BAErrorsConstants`, `BAReportsRepository`, `BAReportsService`, `BATriangularService`, `BAReportsNewDto`,
`BAReportsController`, `BADatabaseRepository`).
**Depends on:** WP1 (SQL must match the migration).
**Do not:** edit tests (WP4 owns tests), frontend, docs.

**Acceptance:**
1. From `app/`: `python3 -m compileall -q backend && python3 ~/.hermes/skills/basisarbitrager/scripts/backend_static_checks.py --root .`
   (compileall clean; static checks report no unresolved relative imports).
2. No standalone string literals in changed modules (the container test in WP4 is the authority; at minimum grep your
   diff for `'min_net_bps'`/`'leg_1'`/`"side"`/`"tss"` typed in code).
3. Import smoke (proves no cycle, resolves names):
   `docker run --rm -w /app -e DB_SOCKET_DIR=/tmp -v $PWD/backend:/app/backend:ro -v $PWD/data:/app/data:ro --entrypoint python basisarbitrager-tests:latest -c "import backend.BAApplication as a; print(len(a.application.openapi()['paths']))"`
   (newest built tests image; a failure mentioning `cannot import name 'memory'` etc. is a cycle — the top-level
   import in `BATriangularService` is the likely culprit).
4. Report: changed files, the compileall/script output lines, the import-smoke line, and the test breakages you expect
   (`test_reports.py` calls with `min_net_bps`, `test_dashboard_history_books.py::test_history_and_reports_use_the_same_all_in_cost`,
   `tests/backend/test_schema.py:201` insert should still pass thanks to DEFAULT 0).

### WP3 — Frontend: Reports page + literals

**Goal:** §5.2 implemented.
**Files:** `frontend/js/pages/reports/index.js`, the literal modules named in §5.2.
**Depends on:** the API shape §3.5 (can start after WP2's contract is fixed in this document; coordinate only through
§3.5).
**Do not:** edit backend or tests (the layout fixture belongs to WP4).

**Acceptance:** from `app/`:
```bash
docker run --rm -w /app -v $PWD/frontend:/app/frontend:ro --entrypoint sh basisarbitrager-tests:latest \
  -c 'for t in strings literals; do echo "--- $t"; node tests/frontend/$t.test.mjs; done'
python3 ~/.hermes/skills/basisarbitrager/scripts/frontend_static_checks.py --root .
```
Both jsdom checks must print all `ok` and exit 0; the static script resolves every import and `node --check`s every
file. Report the printed output.

### WP4 — Tests (backend + frontend jsdom + layout fixture) and the container run

**Goal:** tests prove the feature and the old suite is green.
**Files:** `tests/backend/test_reports.py`, new `tests/backend/test_events.py`, `tests/backend/test_triangular.py`,
`tests/backend/test_dashboard_history_books.py`, `tests/backend/test_database.py` (only if assertions break),
`tests/layout/conftest.py`, `tests/layout/test_layout.py`, new `tests/frontend/reports.test.mjs`.

**Backend test edits/additions (exact):**

- `test_reports.py`:
  - `test_report_numbers`: drop `min_net_bps` from the report-header tuple; assert `p["min_net_bps"] == 0.0`.
  - `test_threshold_decides_what_counts`: replace the `min_net_bps=` calls with the opportunity's level, e.g.
    `from backend.service import BAWatchlistService as watchlist; wl = watchlist.list_watchlist(1)[0]["id"];
    watchlist.patch_watch(wl, min_gap_bps=50)` then `reports.create(1, "hi", minutes=30)` → same expected numbers;
    patch to 85 → `pairs == []` and `pairs_checked == 1`, `samples == 55`; patch to -20 → all 55 hit.
  - `test_report_name_default_and_validation`: delete the two `min_net_bps=...` cases (the kwarg no longer exists).
  - `test_report_api`: remove `min_net_bps` from POST bodies and the two bad-threshold status cases; assert list rows
    include `triangles_found == 0`, `triangles_checked == 0`; final zero-count assertion adds `report_triangles`,
    `report_triangle_routes`, `report_triangle_windows`.
  - **New triangular tests** (build a CEX triple on one exchange: three `H.pair(..., [(ex.id, "spot", sym, 10.0)])`
    with pairs BTC/USDT, ETH/BTC, ETH/USDT; plant history with `H.history_many`; create the opportunity via
    `client.post("/api/triangular", dict(user_id=1, exchange_id=ex.id, market_ids=ids, min_net_bps=50))` — the current
    API takes `market_ids`, never `start_asset`; several older tests in `test_triangular.py` are STALE-skipped with the
    old shape, do not copy them):
    - plant 8 cycles 10 s apart with the gap open in cycles 2,3,4,6: quotes `BTCUSDT=(99.9, 100.0)`,
      `ETHBTC=(0.0999, 0.1)`, `ETHUSDT=(11.0, 11.1)` open and `ETHUSDT=(9.0, 12.0)` closed (net ≈
      `(1.1 * 0.999 ** 3 - 1) * 1e4 ≈ 967.03` bps, the same numbers as `test_triangular.py`'s `PLANTED`);
    - assert `r["triangles_checked"] == 1`, `len(r["triangles"]) == 1`, entry `hits == 4`, `samples == 8`,
      `max_net_bps ≈ 967.03`, `avg_net_bps ≈ 967.03`, `available_s == 40.0`, `longest_s == 30.0`, `windows == 2`,
      `legs == ["BTC/USDT", "ETH/BTC", "ETH/USDT"]` (picked order), `exchange == "bybit"`, `min_net_bps == 50`,
      `best_route == "USDT → BTC → ETH → USDT"`, `window_list` durations `[30.0, 10.0]`; `routes` has ONE row with
      `path == "USDT → BTC → ETH → USDT"`, `legs` labels/sides/fees (verify the order against `find_triangles` with
      `start="USDT"`; expect `[("BTC/USDT","buy",10.0), ("ETH/BTC","buy",10.0), ("ETH/USDT","sell",10.0)]`), `hits == 4`;
    - set the opportunity level to 2000 (`client.patch(f"/api/triangular/{tid}", {"min_net_bps": 2000})`) → new report
      has `triangles == []`, `triangles_checked == 1`;
    - report survives deleting the opportunity (`DELETE /api/triangular/{tid}`) → `GET /api/reports/{id}` still returns
      the triangle with `opportunity_id` None and label text; deleting the markets/pair keeps the labels;
    - a user with only a triangular opportunity (no cross) can create a report;
    - `triangles_found`/`triangles_checked` in the list endpoint.
  - keep the other tests (period, no-data, snapshot, pair-deleted) as they are, replacing any `min_net_bps=`.
- `test_dashboard_history_books.py::test_history_and_reports_use_the_same_all_in_cost`: replace the `min_net_bps=180`
  calls by setting the watch's level first (`from backend.service import BAWatchlistService as watchlist;
  watchlist.patch_watch(wl, min_gap_bps=180)`) then `reports.create(1, "no gas", minutes=30)`; same for the gas case.
- `test_triangular.py`: add one test that the history uses all-in cost: a DEX triangle (like `dex_triangle()`), set
  `dex.jupiter.gas_usd` / `dex.jupiter.quote_usd` so gas is e.g. 20 bps, plant history, `GET /api/triangular/{id}/history`
  and assert the route net is lower by the gas cost than with `gas_usd = 0` (compare the two calls / use
  `pytest.approx`).
- **New `tests/backend/test_events.py`**: a rising-edge event of BOTH types is written and listed. Build a cross world
  (`H.world`, `H.watch` with a min_gap) and a triangular one (3 pairs + `POST /api/triangular` with `market_ids`), put
  quotes on the board (`scheduler._board(quotes.get_market(mid), quote, ts)` like `test_triangular.put_board`) and run
  `triangular.run(ts)` then `BAOpportunityEventRecorder.detect(memory.opportunities(), ts)` (populate
  `memory.opportunities()` with `scheduler.refresh()` or `collector.run_cycle()`). Assert `GET /api/events?user_id=1`
  returns both rows (`type` `cross` and `triangular`, the triangular `label` is the asset path, `size_asset` is the start
  label), a dip closes the row (`ended_at` set), unread counts both, `POST /api/events/seen` clears them.
- `test_database.py`: only if a round-trip assertion breaks; extend `full` (or add a test) so a report with a triangular
  row round-trips `report_triangles`/`_routes`/`_windows` through backup+load (`digest()` already loops `TABLES`).
- Layout: `tests/layout/conftest.py` — `REPORTS` (line 40) becomes a list row with the list fields (`pairs_found`,
  `pairs_checked`, `triangles_found`, `triangles_checked`, no `min_net_bps` on the report row); add a `"reports/1"`
  key to `ROUTES` whose body is the detail payload: report row + one pair (with `min_net_bps`, `routes`,
  `window_list`) + one triangle (with `legs`, `min_net_bps`, `routes` with 3 legs `{label, side, fee_bps}`,
  `window_list`). Add `"reports/1"` to `VIEWS` in `tests/layout/test_layout.py` so the detail is checked at
  1680/1100/400/360 px.
- New `tests/frontend/reports.test.mjs`: mount `ReportsPage` in jsdom (JSDOM globals as in `views.test.mjs`; stub
  `g.fetch` for `/api/reports?user_id=1` → list, `/api/reports/1` → detail payload shaped per §3.5, `/api/settings` →
  whatever the page reads; `session.setMe({id: 1, username: "admin", is_admin: true})`; `page.show("")` for the list,
  `page.show("1")` for the detail; wait a tick; assert the rendered text contains the triangle legs, the route path and
  a leg combination (`buy`/`sell` + fee), and clicking Details shows the routes/windows rows). Runs automatically via
  `tests/frontend/run.sh` (glob `*.test.mjs`).

**Acceptance — run the container suite** (from `/home/luka/Nextcloud/trading-arb/docker/test`, tests-db up):
```bash
cd /home/luka/Nextcloud/trading-arb/app
python3 -m compileall -q backend
python3 ~/.hermes/skills/basisarbitrager/scripts/backend_static_checks.py --root .
python3 ~/.hermes/skills/basisarbitrager/scripts/frontend_static_checks.py --root .
# rebuild the tests image when tests/ or frontend/ changed (check its exit code), then:
cd ../docker/test && docker compose up -d --wait tests-db && docker compose run --rm --no-deps tests
```
Quote the pytest summary line, jsdom lines, layout counts and e2e skip/pass line actually printed. If a container run
dies on a missing image tag, see §8. The tests image mounts: if you run a single backend test without rebuilding the
image, mount `app/backend`, `app/frontend` and the test file (§8).

### WP5 — Docs, diagrams and skill references

**Goal:** §5.3 done; `docs/reports-triangular-plan.md` marked implemented (short status line at the top with the test
numbers from WP4).
**Files:** the docs/diagrams/skill files in §5.3. No code.

---

## 7. Pitfalls that will bite (from the skill)

- **Module cycle**: `BAReportsService` → `BADashboardService` → `BATriangularService`. `BATriangularService` must keep
  the late import (`from .BAReportsService import analyse_triangle` inside `history()`), never a top-level one.
- **Import alias trap**: a service module that defines functions only is imported as a module
  (`from . import BATriangularService as service`), never as a class. `BACostsService` is already imported as `costs`;
  use `costs.all_in_bps`.
- **String literal test**: every new SQL/column/table/key string in backend code goes into the constants files;
  `dict(...)` keyword arguments are fine; `row["min_net_bps"]` is not.
- **`_Run` needs `close()`** after the hit loop or the last window is missing: close every direction's run and the
  aggregate.
- **`period_ms` fallback differs**: report uses `collector.interval_s`; `history()` passes `5.0` (today's 5000 ms
  fallback). Do not move history onto the setting.
- **Threshold comparison stays per type**: cross strict `>`, triangle `>=`. Do not unify.
- **Reports survive deletion**: labels + fees live in the report; `report_triangles.opportunity_id` is `SET NULL`.
- **Frontend unused-key check**: delete `labels.reports.label.threshold`, `labels.reports.stat.threshold`,
  `messages.reports.msg.bpsNet`, `errors.reports.minNetBpsRange` (frontend) in the same step as the backend removal;
  keep `titles.reports.col.netAbove` (reused per row).
- **Local binding shadows `title`/`route`/`polish`**: grep the file after adding imports; the reports page has no local
  `title` binding today (`Card({title: ...})` is a property key, not a binding).
- **Don't touch applied migrations**; 0016 is a new file. Never run it against `docker/database` (his data).
- **Tests**: never cut a test file by marker; edit functions in place. Stale `@pytest.mark.skip(STALE)` tests are not
  yours to revive.

---

## 8. Commands reference (containers only)

- Static (allowed on host): `python3 -m compileall -q backend`,
  `python3 ~/.hermes/skills/basisarbitrager/scripts/backend_static_checks.py --root .`,
  `python3 ~/.hermes/skills/basisarbitrager/scripts/frontend_static_checks.py --root .`.
- jsdom only: `docker run --rm -w /app -v $PWD/frontend:/app/frontend:ro --entrypoint sh basisarbitrager-tests:latest
  -c 'for t in strings literals socket patch reports; do echo "--- $t"; node tests/frontend/$t.test.mjs; done'`
  (run from `app/`; `views.test.mjs` exits early as STALE unless `RUN_STALE_FRONTEND=1`).
- Tests image rebuild when `tests/` or `frontend/` changed: `bash app/tests/docker/build.sh` (check its exit code; a
  failed build leaves the old `latest`). Then from `docker/test`: `docker compose up -d --wait tests-db` and
  `docker compose run --rm --no-deps tests`; whole clone + suite alternative:
  `/home/luka/.hermes/skills/basisarbitrager/scripts/test_clone_e2e.sh`.
- One backend test without rebuilding (tests-db up; mount the tree so new symbols resolve):
  `cd docker/test && docker compose run --rm --no-deps -e TEST_ADMIN_PASSWORD= -e DB_SOCKET_DIR=/run/basisarbitrager-test-db
  -e BASISARBITRAGER_TEST_DB=scratch -v $PWD/../../app/backend:/app/backend:ro -v $PWD/../../app/frontend:/app/frontend:ro
  --entrypoint python tests -m pytest tests/backend/test_reports.py -q -p no:cacheprovider`.
- If a compose run fails on a missing image tag after a VERSION bump, pin the newest built tag instead:
  `VERSION=<built-tag> docker compose up -d --wait tests-db` and `VERSION=<built-tag> docker compose run ...`.
- Image rebuild and the real stack: only when the user orders it. Never commit; never bump VERSION.

---

## 9. Out of scope

- No change to events' backend behaviour (tests only).
- No new settings, no new API parameters, no route changes (`ROUTES` in `test_app.py` unchanged).
- No class rework, no file moves, no touch to `docs/backend/logger-plan.md` or unrelated stale tests.
- No version bump, no build of the real stack, no git.
