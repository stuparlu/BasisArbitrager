# Plan: keep scroll position when live data redraws

Decision (user): option 1, update in place. No save/restore of scroll positions.

## Bug
On a small screen a table (or the order book) is scrolled sideways to see its last columns. The next websocket push redraws it and the scroll jumps back to the left edge, so the end of the table cannot be read. Applies to every element with a scrollbar.

## Root cause (grep-checked)
A push redraws with `render(host, DataTable(...))` = a NEW `div.table-wrap`; a new element starts at `scrollLeft = 0`. The dashboard rebuilt every watch card (and both tables in it) on each push. Scrollable containers in the CSS: `.table-wrap` (table.css), `.scroll-x` (layout.css), `.modal .card` (not redrawn by pushes).

## Design
The scrolling element is created once and never replaced; only what is inside it changes.
- `components/data-table.js`: `DataTable(opts, ctx)` unchanged for callers; new `updateTable(wrap, opts, ctx)` (replaces thead/tbody inside the same `<table>` in the same wrapper) and `showTable(host, opts, ctx)` (first call creates, later calls update; host must hold only the table). `ctx` is passed as 2nd arg to `render`/`rowClass`/`cellClass`. A call site converts by replacing `render(host, DataTable({...}))` with `showTable(host, {...})`.
- Dashboard: one persistent card per watch id (`views` Map): a push updates the card class, the `h2` and the two tables in place; cards are moved only when out of place (moving a node resets the scroll of its tables); removed watches drop their card; the empty-state card is created once.
- Live order book: `body` (`.scroll-x`) is created once and only its children are replaced, so the scroller itself is not recreated (NOT verified in a browser; convert the book to in-place if it still jumps).

## Status
- [x] Step 1: `data-table.js` (updateTable/showTable/ctx) + dashboard persistent cards. Statically checked (`node --check`), not run.
- [ ] Step 2: convert the call sites that redraw on a push (`state` topic: admin general.js x3; `changed` topic: watchlist, users, exchanges, accounts, pairs (list + markets detail), reports list) to `showTable`. Detail views that build several tables in one Card (reports detail, pairs detail) need their own persistent wrapper.
- [ ] Step 3: live order book in place if still needed; settings-card tables (not pushed, skip unless they jump).
- [ ] Step 4: tests (layout test at 480 px: scroll a table, push a frame, `scrollLeft` unchanged; jsdom: `updateTable` keeps the same wrapper element). The dashboard assertions in `tests/frontend/views.test.mjs` may need a look because cards are reused now. Written only after he says so.
- [ ] Step 5: only on his go: frontend image, `--force-recreate --no-deps frontend`, hard reload, screenshot on a narrow window.

## Rule for new views
A view that redraws on a push uses `showTable` (or keeps its own wrapper); a bare `render(host, DataTable(...))` in a pushed view brings the bug back.
