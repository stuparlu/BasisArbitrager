# Plan: small-screen overflow (UI)

## Symptom
- OK: Admin > Settings. The wide table sits in `.table-wrap` (overflow-x:auto), so it scrolls inside its card.
- Broken: Arbitrage > Dashboard at ~350 px. The tables are clipped on the right (Fee bps, Age, Coins unreachable) and nothing scrolls.

## Root causes (from the CSS/JS)
1. `DataTable()` returns a bare `<table>`. Only some callers wrap it in `.table-wrap` (settings, reports). The dashboard, watchlist, pairs, users, exchanges, accounts and the Admin general adapter table do not.
2. `.grid2` is `repeat(auto-fit, minmax(480px, 1fr))`. Below ~520 px of main width the column is still 480 px wide, so the card overflows its parent. This is what clips the dashboard.
3. Clipping happens because an ancestor has less width than its content and no `overflow` rule. `main` has `min-width:0` but no `overflow-x`; `.card` has none either.
4. `.live-grid` second column is `minmax(380px,1fr)` (stacks at 1150 px, but 380 px + padding still overflows below ~430 px). `.modal .card` and `.login .card` have `min-width:340px`.
5. `body{display:flex; min-height:100vh}` and the sticky `.sidebar` (height:100vh) only switch to a column at 760 px. Between 760 and ~1000 px the 230 px sidebar leaves little room for `main`.

## Fix (CSS first, one small JS change)
1. **DataTable wraps itself**: return `<div class="table-wrap">` containing the table (callers that already add `.table-wrap` drop theirs; `settings.js`, `reports/index.js`). This fixes every table at once and any future one. Keep `class` on the `<table>`; `.settings-table` keeps its `min-width`.
2. **Grid**: `.grid2` -> `repeat(auto-fit, minmax(min(480px, 100%), 1fr))`; `.live-grid` second column -> `minmax(min(380px, 100%), 1fr)`. Grid children get `min-width:0`.
3. **Containment**: `.card { min-width:0; max-width:100% }`, `main { overflow-x:hidden }` is NOT used (it hides content); instead content scrolls in `.table-wrap` / `.scroll-x`. Add `.chartbox`, `.orderbook` wrappers to `.scroll-x` if they overflow.
4. **Modals/login**: `min-width:min(340px, 100vw - 24px)`.
5. **Page scroll**: `body` min-height stays; make sure nothing sets `overflow:hidden` on html/body. At <=760 px `main` padding drops to `12px`, sidebar is `position:static` (already).
6. **Breakpoint for the sidebar**: raise the column breakpoint from 760 to 900 px so the main area never gets < ~600 px next to a 230 px sidebar.
7. **Toolbars/rows** already `flex-wrap`; check `.field` inputs with fixed `width` (`input--wide`) get `max-width:100%`.

## Verify
- Static: grep that every `DataTable(` is wrapped exactly once, no double `.table-wrap` nesting; `node --check`, jsdom import smoke.
- Real browser (only when the user orders testing): widths 320, 375, 768, 1024, 1440 on Dashboard, Watchlist, History, Pairs, Live, Reports, every Admin tab, a modal and login. Pass = `document.documentElement.scrollWidth <= innerWidth` (no page-level horizontal overflow) and every table reachable by scrolling inside its wrapper.
- Docker: rebuild frontend image, recreate the frontend container, hard reload (Ctrl+Shift+R), ask for screenshots.

## Out of scope
No redesign into cards/stacked rows for mobile; tables just scroll horizontally.
