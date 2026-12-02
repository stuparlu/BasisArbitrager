# Plan: History tab, free range + zoom/pan

> Status: implemented (v0.10.0). Real-browser feel of wheel/drag was not seen by the implementer.

Interpretation: "configurable on spot" = changeable live in the tab (no reload, no settings page). Scope: Arbitrage > History only (the Live market chart keeps using `markets/{id}/history` unchanged).

## What exists
- UI `views/history.js`: Select "Range" with fixed presets (15 min .. 7 days) -> `GET /api/history?watch_id&minutes`. Two `LineChart`s (price mid, net gap) draw the whole response, no zoom/pan.
- Backend `service/history.py`: window = last N minutes (capped by setting `history.max_minutes`), rows downsampled to <= `points` (default/max from settings `history.default_points` / `history.max_points`, hard 600 in the docs), bucket keeps the best-net moment.
- "268 snapshots" = `stats.raw_points`: rows in the chosen window (1 h / ~13 s cycle ~ 277). It already grows with the window, but the window can only be a preset ending now.
- Retention `collector.history_days` (default 7, max 90) bounds how much data exists.

## Backend
1. `GET /api/history` gets optional `from_ts`, `to_ts` (unix ms). Rules: both given -> use them (inclusive); `minutes` stays as the "last N minutes" shortcut and the default when nothing is given (old callers unchanged). 400 if `from_ts >= to_ts` or not ints; `to_ts` > now is clamped to now. Repository: reuse `quotes.history_rows_between(market_ids, from_ts, to_ts)` (exists, used by reports).
2. The `history.max_minutes` cap must not block "start to end of data": apply it only to the `minutes` shortcut; a from/to window may span the whole retention. `points` stays capped by `history.max_points`, so response size is bounded however far you zoom out.
3. Response adds `bounds: {first_ts, last_ts}` = oldest/newest stored row of this watch's markets (one `MIN/MAX(ts)` query), and `window: {from_ts, to_ts}` actually used. `stats.raw_points` = rows inside the window (the snapshot counter), `stats.points` = rows returned.
4. Zoom detail comes from refetching, not from a bigger payload: each request is the visible window downsampled to <= `points`, so zooming in shows finer data (down to raw cycles) and zooming out shows coarser buckets over more history. The best-net-per-bucket rule stays, so spikes survive zoom-out.
5. Performance check on a scratch DB with ~7 days x 3 markets (~140k rows): time a full-range request. If it is slow, add migration `NNNN_quote_history_market_ts.sql` (index on `(pair_market_id, ts)`) in BOTH `data/migrations/sqlite/` and `postgres/`; otherwise no schema change.
6. Tests (`test_dashboard_history_books.py`, both engines): planted rows with a known pattern; from/to returns exactly the rows inside; counter = rows in window; zoomed window returns more points per hour than a wide one when rows > points; bounds correct; 400 on from>=to and on non-ints; old `minutes` behaviour unchanged; guard test already covers the route.

## Frontend
1. `components/chart.js` `LineChart` gets an optional **view** (visible x-range) and interaction:
   - mouse wheel = zoom around the cursor (x only; y auto-fits the visible values), drag = pan, double-click = reset, two-finger pinch/drag on touch; zoom limited to [bounds.first, bounds.last] and to a minimum span of a few cycles.
   - `onView({from, to})` callback, debounced ~250 ms after the gesture ends; during the gesture the chart redraws instantly from the data it already has (clamped to the view), so it never feels laggy.
   - Tooltip/hover mapping uses the view, not the full data.
2. `views/history.js` keeps ONE shared view state for both charts (price + net gap always show the same x range; zooming either moves both). Controls on the toolbar:
   - Presets (15 min .. 7 days) kept, plus **All data** (bounds.first .. now), plus **From / To** date-time fields (`datetime-local`, empty form rule does not apply: they show the current window). Editing a field applies the window; Enter/blur applies.
   - **Reset** button = back to the default preset (1 hour, ending now, follow on). Double-click on a chart does the same.
3. "Up until now": a *follow* flag. At the right edge (view end ~ latest data) auto-refresh keeps sliding the window with new cycles; panning/zooming away turns follow off (small "paused — jump to now" state; the Reset or a "Now" action turns it back on). Polling never redraws while a gesture is in progress and still uses the `last_run_ms` check and the sequence guard (stale responses dropped).
4. Counter text: `N snapshots in view (showing M) · from–to · best/worst net · % at/above min gap`. N = `stats.raw_points` of the visible window, so it rises when zoomed out and falls when zoomed in. Dates show day + time (range can be days).
5. Layout rules (references/frontend.md): toolbar is `toolbar toolbar--end`; new fields are labelled inputs with the shared `.input` look; the toolbar wraps on narrow screens; charts stay inside their card; canvas touch handling uses `touch-action: none` only on the canvas.
6. Docs/skill: API list (`/api/history` params + `bounds`/`window`), frontend.md (chart view contract, follow flag), plan file marked done.

## Verification (no server unless ordered)
- Backend: pytest on sqlite AND scratch postgres (new tests above), `compileall`.
- Frontend: `node --check`, jsdom pass for the pure parts (view clamping, zoom-around-cursor math, debounce, follow/reset state) with a stubbed `fetch`; headless Chrome on `file://` with the real components for layout at 320/768/1440.
- Not checkable without a server/real data: actual wheel/drag feel and canvas drawing; I will say so and ask for a screenshot/screen recording.

## Open choices (defaults if you don't say otherwise)
- Default range after Reset: last 1 hour.
- Y axis auto-fits the visible window (not fixed to the full data).
- Live market chart keeps the old behaviour.
