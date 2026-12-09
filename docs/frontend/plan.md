# Frontend plan — opportunities, triangular, cards (state at 0.22.2)

One plan per layer: this file (frontend), `docs/backend/plan.md`, `docs/database/plan.md`; the matching diagrams are
`docs/frontend/diagrams/frontend.mmd` (and `pages/`, `components/`, `api/`, `strings.mmd` beside it).

**Status:** steps 1–10 are built and in the images at `0.22.2` (jsdom **ALL OK**, layout **33 passed / 12 skipped**, e2e
**4 / 2**). What is left is §4. Read-only: no order placement.

## 1. Decisions that bind this layer

1. **Dashboard shows only the collector state and its controls.** No pair or opportunity elements.
2. **The Opportunities tab** (was Watchlist) sits right after Dashboard and has two subtabs, **Cross-Exchange** and
   **Triangular**; adding and removing opportunities happens there. History has the same two subtabs and owns the
   triangular history tables.
3. **One base card:** `components/opportunity-card.js` (`OpportunityCard`: persistent `el`/`head`/`body`, `setHeader`,
   `setEnabled`, `update()`/`tick()` in place, optional fold); `CrossExchangeOpportunityCard` and
   `TriangularOpportunityCard` are subclasses that load their own data. Cards are compact (title + net bps) and open a
   detail modal with the full markets/routes or hits; a card is 440 px grid minimum, the modal 80 vw wide; negative net
   bps is red, positive green.
4. **Triangular = three markets of ONE exchange, any market type** (spot, perp, dex): the add form lists every enabled
   exchange and every enabled market of the chosen venue, and validates a closed loop. Legs are chosen by the user — there
   is no "suggest legs" action.
5. **Strings:** `frontend/js/strings.js` exports a frozen `S`, grouped by category, read by property (`S.nav.dashboard`).
   No user-visible literal in frontend code: add the text to `strings.js` first. Every backend error key must exist here
   with the same placeholders; `tests/frontend/strings.test.mjs` checks that every `S.*` reference resolves and no key is
   unused.
6. **DEX markets look and behave like CEX markets**; there is no DEX-specific card.
7. **A push must not reset scroll or typed text**; tables scroll inside their own wrapper; layout and jsdom tests are
   updated in the same pass as the view.
8. Views are `View`/`Page` subclasses (`core/view.js`, `core/page.js`): `show()` restarts and calls `onShow()`, `hide()`
   stops and calls `onHide()`. Components are functions; form fields are classes.

## 2. What exists (0.22.2)

- Pages: `pages/arbitrage/` (Dashboard, Opportunities cross + triangular, Events, History, Live), `pages/admin/`
  (General, Users, Exchanges, Tokens, Accounts, Account, Settings, Database), `pages/login`, `pages/pairs`, `pages/reports`.
- `core/`: `socket.js` (one browser↔backend socket, topics `changed`, `state`, `dashboard`, `live`…), `view.js`, `page.js`,
  `api.js`, `life.js`, `dom.js`, `format.js`.
- Cards and components: `components/opportunity-card.js` base, `pages/arbitrage/cards/{cross-exchange,triangular}.js`,
  `components/{button,card,table,modal,chart}.js`, form fields under `components/fields/`.
- Live page: a book the cycle has not fetched yet says so in the table (`live.msg.bookPending`), the toolbar prints the
  book's age (`live.msg.bookAge`), and a book error from the pushed `state.errors` replaces the table.

## 3. Done (history, one line per step)

| step | what | version |
| --- | --- | --- |
| 1–2 | constants: frozen `S`, every category, `fill(S.x.y, {…})` for variable text, parity test | 0.18–0.19 |
| 4 | base `View`/`Page` classes; all 13 tab views extend `View`, Arbitrage/Reports/Admin extend `Page` | 0.19 |
| 5 | `OpportunityCard` base + `CrossExchangeOpportunityCard`, updated in place, one-second Age ticker | 0.19 |
| 6 | Watchlist → **Opportunities** right after Dashboard; Cross-Exchange subtab holds the cards moved off the Dashboard; Dashboard is collector state only; DEX cycles card and its strings deleted | 0.20 |
| 9 | `TriangularOpportunityCard` + Triangular subtab (`#arbitrage/opportunities/triangular`), three-market add form, watches table, history | 0.20 |
| 10 | Events view: list, unread-only filter, unread counter, mark all seen; refreshed from the dashboard push | 0.20 |
| 13 | **exchange streams removal**: `components/feed-state.js` deleted; Live feeds card, exchange Websocket column, websocket-limits card, the `feed` key prefix, the cross-card Source column, `api.feeds` and ~25 texts gone; `core/socket.js` and every push topic untouched | 0.21.0 |
| 16 | Live page shows the book's pending state, its age and a book error from `state.errors` (`bookPending`, `bookAge`); dead `noFetcher`/`fetchFailed` removed | 0.22.0 |
| 19 | triangular add form loses the spot filter and the cex-only exchange list: any enabled exchange, any enabled market of the venue (`triangular.needSpot`/`needCex` deleted) | 0.22.2 |

## 4. Open work

1. Card clean-up (summary line, fewer columns, filters) and the class rework of the rest of the frontend, in small steps,
   each agreed before it starts.
2. The detail modal / sizing rules above were built but are still only statically checked (jsdom covers behaviour, the
   layout suite covers alignment and no sideways scrolling — the modal itself wants a real look in the browser).

## 5. Rules that stay

- Everything runs in containers; the real stack is touched only when he says so.
- No user-visible literal in frontend code; a new text is a new `strings.js` key first.
- Language: English only; the structure allows another language later.
