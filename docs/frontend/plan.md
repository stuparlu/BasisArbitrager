# Frontend plan — opportunities, triangular arbitrage, clean classes

Split into one plan per area: `docs/backend/plan.md`, `docs/frontend/plan.md`, `docs/database/plan.md`
(the matching diagram is `docs/frontend/diagrams/frontend.mmd`). This file owns the frontend work.

Status: PLAN AGREED. Steps 9-10 DONE: Opportunities has Cross-Exchange and Triangular subtabs; the Triangular panel uses
`TriangularOpportunityCard`; the Events view shows the log and unread counter. Next: step 11 (card clean-up/class
rework). No test run yet.
Wording: "circular" and "triangular" are the same thing; the UI and the code say **Triangular**.
Read-only: no order placement. We work in small steps, one at a time, each agreed before it starts.

## 1. Decisions that bind this layer

1. **Dashboard** shows only the collector state and its controls. No pair elements.
2. **Watchlist tab is renamed Opportunities** and sits right after Dashboard. It has two subtabs, **Cross-Exchange**
   and **Triangular**, and holds the cards that today sit on the Dashboard. Add and remove of entries happens there.
3. **Frontend cards:** one base card UI element; `CrossExchangeOpportunityCard` and `TriangularOpportunityCard` are
   subclasses that load their own data.
4. **Triangular opportunity** = a set of pairs on ONE exchange; both directions of every closed loop are tried.
   Legs are chosen by the user, never auto-created (so the UI has no "suggest legs" action).
5. **Strings:** one constants file for the frontend and one for the backend (separate concerns), grouped by category;
   code reads strings by key, never hardcoded. This covers UI texts, backend error texts, settings labels and help
   texts, log lines and messages. Backend errors reach the UI as a key plus parameters and the frontend prints the
   text, so the texts are not the same strings as in the backend.
6. **Class rework:** the whole backend and frontend, but only in small steps. For now only what this plan lists.
7. **DEX markets** look and behave like CEX markets in the UI; there is no DEX-specific card.
8. Earlier rules that stay: no parallel pipelines (reuse collector, feeds, board, history); no auto-created leg pairs;
   detected events must be stored (event log, step 10).

## 2. What exists today (verified)

- Before step 4 the frontend views were factory functions returning `{id, label, el, show(), hide()}`; step 4 replaced
  them with `View`/`Page` subclasses. Components are still functions (Button, Card, DataTable); form fields are classes.
- The DEX cycles card exists on the Dashboard today (it only appears when two DEX markets are watched).
- Triangular today has its own page and its own card; its legs only work if the pairs are also cross entries on the
  watchlist.
- `frontend/js/strings.js` already exists with all UI texts (557 keys, steps 1-2 DONE).

## 3. Target design

**Frontend:** `OpportunityCard` (header, summary line, fold, update in place) with subclasses that fill the body.
Each subtab owns one list of cards.

**Strings:** frontend `strings` module, grouped by category (navigation, buttons, tables, errors, settings, ...).
Access by key, with a test that every key used in code exists and no unused or hardcoded text remains. API errors:
`{error: {key, params}}` instead of free text; the frontend fills the text from the key and params.

## 4. Steps owned by this layer (global numbers preserved)

1. **DONE:** Frontend constants: `frontend/js/strings.js` exports a frozen `S`; category `nav` (sidebar items, brand,
   page titles, tab names) is switched to keys (`S.nav.tabs.arbitrage.dashboard`). jsdom 94 ok, layout 45 passed; no
   visible change. Not yet rebuilt into the frontend image.
2. **DONE:** Frontend constants, all categories (557 keys): nav, common (incl. `unit` templates), app, login,
   components, core, dashboard, watchlist, live, history, pairs, triangular, reports, admin. Text with variable parts
   uses `fill(S.x.y, {name: value})`. `tests/frontend/strings.test.mjs` checks that every `S.*` reference resolves and
   every key is used. Deliberately still literals: glyphs and `–` placeholders, developer error messages, the
   boot-failure text in `main.js`, the chart tooltip markup, data formatting such as `{exchange} ({chain})`. jsdom 98
   ok, layout 45 passed; not yet rebuilt into the frontend image.
4. **DONE:** Frontend: base `View`/`Page` classes (`frontend/js/core/view.js`, `frontend/js/core/page.js`). All 13 tab
   views extend `View` (id/label/el + one lifecycle; `show()` restarts it and calls `onShow()`, `hide()` stops it and
   calls `onHide()`); the Arbitrage, Reports and Admin pages extend `Page`. No visible change. Static checks only
   (refactor rule): 52 JS files pass `node --check`, ESLint `no-undef` clean. Tests not run/updated yet; the imports
   that now break are `tests/frontend/views.test.mjs` (`createDashboard`, `createLive`, `createHistory`,
   `createWatchlist`) and `tests/frontend/feeds.test.mjs` (`createExchanges`, `createSettings`, `createGeneral`).
5. **DONE:** Frontend: `components/opportunity-card.js` is the base `OpportunityCard` (persistent `el`/`head`/`body`,
   `setHeader`, `setEnabled`, `update()`/`tick()` in place, optional `collapsible`); `pages/arbitrage/cards/cross-exchange.js`
   holds `CrossExchangeOpportunityCard` with today's header, two tables and Age ticker, moved as is. The Dashboard keeps
   one card per watch id and calls `update()` on a push / `tick()` once a second. No visible change. Static checks:
   54 JS files pass `node --check`, ESLint `no-undef` clean; tests not run (refactor rule).
6. **DONE:** Watchlist tab renamed **Opportunities** (`views/opportunities.js`, id `opportunities`, old `#watchlist`
   aliased) and placed right after Dashboard; it has the Cross-Exchange subtab and holds the cards moved from the
   Dashboard (one `CrossExchangeOpportunityCard` per opportunity, updated in place, Age ticker) plus the existing
   management table and add form. Dashboard is now collector state and controls only. The DEX cycles card and its
   strings are removed. Static checks: 54 JS files pass `node --check`, ESLint `no-undef` clean; no test run
   (refactor rule). Tests to update in the final pass: `tests/frontend/views.test.mjs` (old path/import, changed
   `watchlist` key), `tests/layout/test_layout.py` (`VIEWS`), `tests/layout/test_scroll.py` (case), and
   `test_dashboard_columns.py` / `test_dashboard_stack.py` (the cards now live on Opportunities, not Dashboard).
9. **DONE:** `TriangularOpportunityCard` + the Triangular subtab: the top-level Triangular tab is gone; Opportunities
   switches between Cross-Exchange and Triangular (`#arbitrage/opportunities/triangular`); the triangular panel keeps
   the three-market add form, watches table and history, with one card per opportunity from the pushed `triangles` data.
10. **DONE:** the Events view (list, unread-only filter, unread counter, mark all seen) on the Arbitrage page; the tab
    refreshes from the dashboard push after every collector cycle. (The event table is `docs/database/plan.md`; the
    backend `detect` is `docs/backend/plan.md`.)
11. Frontend part: card clean-up (summary line, fewer columns, filters) and class rework of the rest of the frontend,
    in small steps.
    **UI refinement (code, not tested):** opportunity cards are compact (title + route/triangle net bps) and open a
    detail modal with the full markets/routes or hits; both Opportunities subtabs put the watches list and add form at
    the top, cards below; History has Cross-Exchange and Triangular subtabs and owns the triangular history tables.
    User's sizing rules: the detail modal is 80vw wide; cards are 100% larger than the first compact version
    (440px grid minimum, doubled padding/title/row size); negative net bps is red, positive green (compact rows and
    modal tables).

## 5. Settled points for this layer

- **DEX cycles:** the card does not exist as a feature and must not exist; remove it in step 6. In the UI a DEX market
  behaves like a CEX market; the DEX adapter and its settings handle the differences.
- **Strings in code:** properties (`S.nav.dashboard`), so a typo fails at once. No user-visible literal in frontend
  code; add the text to `strings.js` first.
- **Language:** English only; the structure allows another language later.

## 6. Rules that stay

- Everything runs in containers; the real stack is touched only when you say so.
- A push must not reset scroll or typed text; tables scroll inside their own wrapper; layout and jsdom tests are
  updated in the same pass.
