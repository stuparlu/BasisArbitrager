# Frontend plan — opportunities, triangular, cards (state at 0.22.2)

One plan per layer: this file (frontend), `docs/backend/plan.md`, `docs/database/plan.md`; the matching diagrams are
`docs/frontend/diagrams/frontend.mmd` (and `pages/`, `components/`, `api/`, `strings.mmd` beside it).

**Status:** steps 1–10 are built and in the images at `0.22.2` (jsdom **ALL OK**, layout **33 passed / 12 skipped**, e2e
**4 / 2**). What is left is §4. Read-only: no order placement.

## 1. Decisions that bind this layer

1. **Dashboard shows only the collector state and its controls.** No pair or opportunity elements.
2. **The Opportunities tab** (was Watchlist) sits right after Dashboard and has two subtabs, **Cross-Exchange** and
   **Triangular**; adding and removing opportunities happens there. History has the same two subtabs and both render the SAME
   chart panel (`views/history/panel.js`: price + net-gap charts, one window, presets/All/custom, zoom/pan, live follow); the
   triangular subtab adds the triangles and windows tables from the same fetch.
3. **One base card:** `pages/arbitrage/views/opportunities/opportunity-card.js` (`OpportunityCard`: persistent `el`/`head`/`body`, `setHeader`,
   `setEnabled`, `update()`/`tick()` in place, optional fold); `CrossExchangeOpportunityCard` and
   `TriangularOpportunityCard` are subclasses that load their own data. Cards are compact (title + net bps) and open a
   detail modal with the full markets/routes or hits; a card is 440 px grid minimum, the modal 80 vw wide; negative net
   bps is red, positive green. A triangular card lists **both directions of its loop** (`result.directions`: every priced
   direction, best first, each flagged `hit`), not just the found ones — a loop can only earn one way round, so a card fed
   by `hits` alone could never show the reverse. **A detail modal is live**: `openModal` takes `onClose`, the card keeps the
   modal's hosts and patches them (`showTable`) on every push, and its Age column counts on once a second. The triangular
   modal opens with its three legs and both sides of their book (`Markets`, one shared table with the cross modal:
   `views/opportunities/markets-table.js`) above the token-symbol line, then the hits.
4. **Triangular = three markets of ONE exchange, any market type** (spot, perp, dex): the add form lists every enabled
   exchange and every enabled market of the chosen venue, and validates a closed loop. Legs are chosen by the user — there
   is no "suggest legs" action.
5. **Strings:** the texts live under `frontend/js/common/literals/`, **one module per KIND**. The app-level kinds sit
   at the top — `errors/ErrorsLiterals.js`, `messages/MessagesLiterals.js` — and the UI-element kinds under
   `components/<kind>/`: `titles/`, `buttons/`, `labels/`, `notes/`, `empty/`, `placeholders/`, `badges/`, `texts/`
   (catch-all), each `static <kind> = new TextGroup(<kind>, {…})`, read as `S.<kind>.<screen>.<group>.<key>`
   (`S.titles.dashboard.col.market`, `S.messages.admin.users.msg.renamed`, `S.errors.auth.notLoggedIn`), never a literal.
   The kind is set by a container (`col`, `title`, `btn`, `msg`, `label`, …), never by a leaf that happens to share a
   group's name; the old group name is kept in the path so two groups with the same leaf do not collide.
   `common/literals/index.js` is only the single import point (`S` + `fill`). Machinery in `common/text/`: `TextMessage extends String`
   (carries its key, `.fill(params)`) and `TextGroup` (nested dict → frozen namespace, lists frozen too). No user-visible
   literal in frontend code: a new text is a new key in the kind module first. Every backend error key must exist here with
   the same placeholders; `tests/frontend/strings.test.mjs` checks that every `S.*` reference resolves and no key is unused.
   A missing key is `undefined` here (the test is the guard, there is no import-time throw like the backend): one text
   object per key would need a `Proxy`, which breaks `JSON.stringify`/devtools for the parity test.
6. **DEX markets look and behave like CEX markets**; there is no DEX-specific card.
7. **A push must not reset scroll or typed text**; tables scroll inside their own wrapper; layout and jsdom tests are
   updated in the same pass as the view.
8. Views are `View`/`Page` subclasses (`core/view/view.js`, `core/view/page.js`): `show()` restarts and calls `onShow()`, `hide()`
   stops and calls `onHide()`. Components are functions; form fields are classes.

## 2. What exists (0.22.2)

- Pages: `pages/arbitrage/` (Dashboard, Opportunities cross + triangular, Events, History, Live), `pages/admin/`
  (General, Users, Exchanges, Tokens, Notifiers, Accounts, Account, Settings, Database), `pages/authentication/` (login), `pages/pairs`, `pages/reports`.
- `common/`: `text/` (`TextMessage`, `TextGroup`, `fill`) and `literals/` — app-level kinds `errors/`, `messages/` at the
  top, UI-element kinds under `literals/components/` (titles, buttons, labels, notes, empty, placeholders, badges, texts);
  `common/literals/index.js` assembles `S` from them.
- `api/` (split 9 Dec): **one class sends** — `transport/index.js` holds `class Transport` + `transport`, the only module in the UI
  that calls `fetch` (`get(path, query)`, `post`, `patch`, `put`, `delete`, `upload(path, file)`, `url(path)`,
  `request(path, opt)`, `onUnauthorized(fn)`, and `errorText` for the key→text mapping). **Everything else only describes** — one
  module per backend RESOURCE, each function one line of method + path + payload, no fetch and no error handling — **grouped the
  way the UI is**: `arbitrage/` (`dashboard` = dashboard + history, `events`, `markets`, `pairs`, `triangular`, `watchlist`) and
  `administration/` (`accounts`, `database`, `exchanges`, `notifiers`, `settings`, `tokens`, `users`) — several peers each, named files. Every
  other group is a folder with its own `index.js` named after the backend controller that answers it: `authentication/` (login
  flow), `collector/` (state · refresh · the on/off switch), `system/` (the app info) and `reports/`. `index.js` is the single import
  point, so pages still call `api.<resource>.<action>()` with an unchanged shape. Paths stay in `ApiRouteLiterals`;
  `literals.test.mjs` fails on a hand-built path in `api/` and on a `fetch(` outside `api/transport/index.js`.
- `core/` (restructured 9 Dec): a FOLDER groups peers of one kind (never a single file — a lone concern stays a file, the backend's
  `common/` rule), files are named after the class they hold, and a thing that owns state is a class with its ONE instance at the
  bottom of its module.
  - `dom/` (`query.js`: `$`, `$$` | `build.js`: `esc`, `append`, `h`, `clear`, `render` | `patch.js`: `patch`, private `sync`);
  - `view/` — the lifecycle-bound base layer: `view.js` (`View`), `page.js` (`Page`), `lifecycle.js` (`Lifecycle`, one per view:
    `every`, `live`, `changed`, `on`, `stop`);
  - `state/` — server-owned state cached in the tab: `session.js` (`Session` + `session`: `me`, `users`, `activeId`, `isAdmin`,
    `setMe`, `refreshUsers`, `onChange`), `settings.js` (`Settings` + `settings`: `load`, `get`, `ms`);
  - `connection/` — the one live transport, its entry `index.js` (class `Socket` + `socket`: `start`, `stop`, `connected`,
    `onStatus`, `onUnauthorized`, `subscribe`, private `_keyOf`/`_send`/`_dispatch`/`_open`).

  Nothing else is core: the chart's axis maths (`zoomView`, `panView`, `atRightEdge`) sits with the chart that uses it, in
  `components/display/viewport.js`, and value/time formatting (`fmt`, `fmtQty`, `fmtTime`, `fmtBytes`, `shortSymbol`) is
  framework-free display help shared by pages and components, so it is `common/format/index.js`.
- **Shared components** (`components/`, only what two or more pages use; step 30): `primitives/` (badge, button, card,
  stats), `inputs/` (form, dropdown, password-form, `fields/`), `display/` (data-table, chart + its `viewport.js` maths, order-book, settings-card),
  `feedback/` (dialog, toast, collector-status), `shell/` (sidebar, tabs).
- **Every Arbitrage view is a folder** with `index.js`; a view that owns subtabs gives each its own subfolder with its own
  `View` (`index.js`) and, where it has one, its card. So `views/history/` = `index.js` (tab chrome) + `panel.js`
  (`HistoryPanel`: toolbar, window, presets, zoom/pan, live follow — the SAME panel in both subtabs) +
  `cross-exchange/index.js` and `triangular/index.js` (each renders the panel and the triangular one adds its
  triangles/windows tables from the same fetch), and `views/opportunities/` = `index.js` + `opportunity-card.js` +
  `markets-table.js` (the one markets table both detail modals draw) + `cross-exchange/{index.js, card.js}` +
  `triangular/{index.js, card.js}`; the single-concern views (`dashboard/`, `events/`, `live/`, `pairs/`) are folders with
  just `index.js`. The Triangular subtab of History no longer lives in the Opportunities view.
- **Page-owned parts** live inside the page: `pages/arbitrage/views/opportunities/` is the Opportunities tab — `index.js`
  (tab chrome + which subtab, no data), `opportunity-card.js` (base), and one folder per subtab:
  `cross-exchange/{index.js (CrossExchangeView), card.js}` and `triangular/{index.js (TriangularView), card.js}`.
  Both subtabs are `View` subclasses owning their own lifecycle — only the visible one is subscribed. The page heading's
  `(user)` is filled by the parent. Rule: one consumer = the page owns it; two or more = `components/`.
- Live page: a book the cycle has not fetched yet says so in the table (`live.msg.bookPending`), the toolbar prints the
  book's age (`live.msg.bookAge`), and a book error from the pushed `state.errors` replaces the table.
- **Notifiers (Admin > Notifiers, `pages/admin/views/notifiers.js`)**: the table (id, name, service, users, enabled toggle,
  Config / Test / Delete) and an add form whose inputs are built from the chosen service's descriptor (`GET
  /api/notifiers/services`): a `PasswordField` for a secret, a `SelectField` for a fixed choice, else a `TextField`, labels from
  a static `FIELD_LABELS` map. The config card is prefilled with the non-secret values and an empty password box; a secret sent
  empty keeps the stored one. The view subscribes to `changed` `notifiers`; the resource is `api/administration/notifiers.js`
  (admin routes + the user's `mine` routes).
- **The user's Notifications card (Admin > Account / "My login", `pages/admin/views/account.js`, every user)**: a table of the
  user's entries (notifier name via `title()`, address, Delete) and an add form (enabled notifier + address) from
  `api.notifiers.mine()`; several entries per user are allowed (each gets the digest); with no enabled notifier the empty text
  replaces the form.

## 3. Done (history, one line per step)

| step | what | version |
| --- | --- | --- |
| 1–2 | constants: frozen `S`, every category, `fill(S.x.y, {…})` for variable text, parity test | 0.18–0.19 |
| 4 | base `View`/`Page` classes; all 13 tab views extend `View`, Arbitrage/Reports/Admin extend `Page` | 0.19 |
| 5 | `OpportunityCard` base + `CrossExchangeOpportunityCard`, updated in place, one-second Age ticker | 0.19 |
| 6 | Watchlist → **Opportunities** right after Dashboard; Cross-Exchange subtab holds the cards moved off the Dashboard; Dashboard is collector state only; DEX cycles card and its strings deleted | 0.20 |
| 9 | `TriangularOpportunityCard` + Triangular subtab (`#arbitrage/opportunities/triangular`), three-market add form, watches table, history | 0.20 |
| 10 | Events view: list, unread-only filter, unread counter, mark all seen; refreshed from the dashboard push | 0.20 |
| 13 | **exchange streams removal**: `components/feed-state.js` deleted; Live feeds card, exchange Websocket column, websocket-limits card, the `feed` key prefix, the cross-card Source column, `api.feeds` and ~25 texts gone; `core/connection/index.js` and every push topic untouched | 0.21.0 |
| 16 | Live page shows the book's pending state, its age and a book error from `state.errors` (`bookPending`, `bookAge`); dead `noFetcher`/`fetchFailed` removed | 0.22.0 |
| 19 | triangular add form loses the spot filter and the cex-only exchange list: any enabled exchange, any enabled market of the venue (`triangular.needSpot`/`needCex` deleted) | 0.22.2 |
| 20 | **strings split**: texts under `js/common/literals/` as one module per KIND, kind-first key paths (`S.titles.dashboard.col.market`), machinery `js/common/text/` (`TextMessage` + `TextGroup` + `fill`), `common/literals/index.js` is only the import point; all 693 references rewritten mechanically; `errorText` and the Dashboard Collecting button made boxed-String safe | working tree |
| 20b | text modules moved under `literals/text/` (`text/messages/`, `text/components/<kind>/`); `errors/` stays a sibling of `text/`; keys untouched, only the barrel's import paths and the `TextGroup` import depth changed | working tree |
| 21 | Reports page shows triangular results: "Triangles found" column, per-row "Net above", "Triangles with arbitrage" stat, Triangles table with expandable routes (path, 3 legs with side + fee) and windows; threshold field removed; jsdom `reports.test.mjs`, layout `reports/1` at four widths | working tree |
| 30 | **components categorized by sharing**: `components/{primitives,inputs(with fields/),display,feedback,shell}` hold only what two or more pages use; page-owned parts stay in the page — the Opportunities tab is now a folder `pages/arbitrage/views/opportunities/{index.js, opportunity-card.js, cross-exchange/card.js, triangular/index.js, triangular/card.js}`; imports rewritten by path resolution, test imports updated; `diagrams/components/components.mmd` rewritten, cards/fields diagrams follow the code | working tree |
| 31 | **notifiers UI**: Admin > Notifiers view (`views/notifiers.js`) built from the service descriptor + `api/administration/notifiers.js`; the user's Notifications card on `views/account.js` (`mine`/`addEntry`/`removeEntry`); jsdom `notifiers.test.mjs`; layout `admin/notifiers` view and `/api/notifiers*` stubs | working tree |

## 4. Open work

1. Card clean-up (summary line, fewer columns, filters) and the class rework of the rest of the frontend, in small steps,
   each agreed before it starts. Strings are done (step 20); the next structural step is the file/class names of
   `components/`, `core/` and `pages/` (one class per file, PascalCase), with the diagram approved before any file moves.
2. The detail modal / sizing rules above were built but are still only statically checked (jsdom covers behaviour, the
   layout suite covers alignment and no sideways scrolling — the modal itself wants a real look in the browser).
3. **The literal programme (§5)** — texts are done; routes, icons, vocabulary, numbers, colours and CSS values are not.
   Its steps run one at a time, in the order below.
4. **Small-screen sizing of the two opportunity cards** (bug reported 13 Dec) — plan in §7, one step at a time.

## 5. Literal programme — target structure and what is not categorized yet (measured at step 20)

His order: **all literals**, not only texts. `S` holds texts only — an id, a route, an icon, a number or a colour never
goes into it. `errors` stays its own module (a coded API error path shared with the backend, not UI text).

```
js/common/
  text/                              machinery: TextMessage, TextGroup, fill
  literals/
    errors/ErrorsLiterals.js         S.errors.<group>.<key>  (157)
    text/                            every other TEXT literal
      messages/MessagesLiterals.js   S.messages.…  (155)  msg · confirm · prompt · tip
      components/<kind>/…            S.<kind>.…    titles, buttons, labels, notes, empty, placeholders, badges, texts
    icons/IconLiterals.js            glyphs by role
    routes/RouteLiterals.js          page ids, view ids, hrefs, DEFAULT_VIEW, LEGACY, MOVED_TO_ADMIN, '#'
    routes/ApiRouteLiterals.js       the 33 API paths; every api/<resource>.js builds its URLs from them
    vocabulary/VocabularyLiterals.js socket topics, `what` values, settings keys, close codes
    colours/ColourLiterals.js        every JS colour (series palette; axis/text colours read the CSS tokens)
    dimensions/DimensionLiterals.js  every JS px size: margins, radii, line widths, font size, DataTable widths/minWidths
    counts/CountLiterals.js          counts and caps: chart ticks, point threshold
    ratios/RatioLiterals.js          fractions: y padding, zoom steps, backoff jitter
    time/TimeLiterals.js             every ms/s value (ping, silence, backoff, toasts, ticks, refetch, chart minSpan)
css/literals.css                     CSS-owned numbers + colour tokens + the breakpoint values
```

Numbers are filed by KIND, not by the component that uses them (the backend's `BADatabaseLiterals`/`BAHttpLiterals`
precedent): the chart reads `ColourLiterals.SERIES`, `DimensionLiterals.PLOT_LEFT`, `CountLiterals.CHART_TICKS`,
`RatioLiterals.ZOOM_STEP`, `TimeLiterals.CHART_MIN_SPAN` — four modules, no `ChartLiterals`.

| family | where it lives today | size (measured) | target |
| --- | --- | --- | --- |
| user-visible text | `S` (kind modules) | 707, 10 kinds | **DONE** (step 20); the files move under `text/` in step 20b |
| page ids, hrefs, old URLs | `app.js` 15–17, 20–22, 34, 54–56; `pages/*/index.js` | 9 legacy rows, 3 moved-to-admin ids, 3 page ids + 3 hrefs, 13 view ids + 2 `DEFAULT_VIEW`, the `#` prefix | `literals/routes/RouteLiterals.js` |
| API paths | `api/` (one module per resource) | 33 | `literals/routes/ApiRouteLiterals.js` — no exception |
| icons / glyphs | `app.js` nav + most views | 13 distinct, 99 occurrences (`·`×40, `–`×20, `…`×10, `●`×6, `—`×5, `✕`×4, `→`×4, `≥`×3, `▾`×2, `▸`×2, `⚙`, `▤`, `⇄`) | `literals/icons/IconLiterals.js` |
| push + settings vocabulary | `app.js:63`, `core/view/lifecycle.js`, views, `core/state/settings.js` callers | 4 topics, 12 `what` values, 4 setting keys, 2 close codes (4401, 4403) | `literals/vocabulary/VocabularyLiterals.js` |
| time numbers | `core/connection/index.js`, `components/toast.js`, `app.js:48`, `pages/admin/views/general.js`, `views/history.js`, `views/dashboard.js` | ~12 (ping 20 s, silence 50 s, backoff 500 ms→15 s, banner 1.5 s, toast 3.5/8 s, reload 1.2 s, refetch 250 ms, tick 1 s, chart `minSpan` 30 s) | `literals/time/TimeLiterals.js` |
| px sizes in JS | `showTable`/`DataTable` callers, `pages/arbitrage/cards/*`, `components/chart.js` | 38 `width`/`minWidth` values + plot margins L66 R12 T8 B24, point radius 2.2, line width 1.6, font 11px | `literals/dimensions/DimensionLiterals.js` |
| counts and caps in JS | `components/chart.js` | tick count 4, "draw points under 60" | `literals/counts/CountLiterals.js` |
| fractions in JS | `components/chart.js`, `components/display/viewport.js`, `core/connection/index.js` | y padding 0.08, zoom steps 0.03 / 0.0015, backoff jitter 0.7/0.6 | `literals/ratios/RatioLiterals.js` |
| colours in JS | `components/chart.js` | 8 series colours + 2 axis colours that duplicate CSS tokens | `literals/colours/ColourLiterals.js`; the axis/text colours read the CSS tokens |
| CSS numbers | 16 stylesheets | 213 `px`; ~10 structural (control height 29, sidebar width, card 440 / grid 640 / live 480, table padding, modal width) | `css/literals.css` |
| CSS colours | `base.css` `:root` tokens + 6 one-offs; duplicated in `chart.js` | 10 tokens, 6 one-offs | tokens only; JS reads them via `getComputedStyle` |
| breakpoints | `css/layout.css` | 2 (`900px`, `1150px`) | declared as `--bp-compact` / `--bp-wide` in `css/literals.css`; the `@media` rules keep the literal number with a comment (no `var()` in `@media`) |
| `index.html` | shell | 6 (doctype, lang, charset, viewport, title fallback, asset paths) | documented exemption |

### core/ (done 9 Dec)

`core/dom.js` held three concerns (query, build, patch-and-sync) and `session.js`/`settings.js`/`socket.js` mixed a singleton
object with free functions hanging off the module (`setMe()`, `refreshUsers()`, `loadSettings()`, `setting()`, `ms()`), while
`lifecycle` was a factory returning a closure bag that owns timers. Now: `core/{dom,view,state}` by kind (`core/dom/{query,build,patch}.js`, `core/view/{view,page,lifecycle}.js`,
`core/state/{session,settings}.js`, `core/connection/index.js`), class
`Lifecycle` with `View` doing `new Lifecycle()`, and class + singleton-bottom modules for session/settings/socket — every
operation is a method of the singleton (`session.setMe(u)`, `settings.load()`, `settings.get(k)`, `settings.ms(k)`). 45 files
had their imports repointed; `patch.test.mjs`, `views.test.mjs` and `literals.test.mjs` follow the new paths. Verified against
the built `0.22.2` tests image with the working tree mounted: backend 338 passed / 23 skipped, jsdom **ALL OK**, layout
**33 passed / 12 skipped**, e2e **4 / 2** — and e2e now runs TWICE on the same clone (the fixture used to rotate the admin
password to a random value, so a second run got 401; `CHANGED_PW` is a fixed, long-enough suffix and login falls back to it).

### DEX legs show symbols (bug, 10 Dec)

A Jupiter pair is registered under its token ADDRESSES (`So111…`/`EPjF…`), and the triangular card printed the board's asset key
(`solana:Es9vMF…`) as its header and as the hit path — unreadable. Identity and display are now separate: `evaluation.market_assets`
still keys everything (`chain:address`), while `evaluation.market_leg(m)` (market symbol, else token symbols) and
`evaluation.market_names(m)` (`{asset key: symbol}`) supply what is shown. `BAEvaluationTriangleFinder.row(..., names=…)` builds
`path` and `start_label` from the names and keeps the raw keys on the legs; the detector passes labels/names (also for the event
labels and `size_asset`); `BATriangularService.view()` returns `start_label`, `markets[].label` (symbols) and `markets[].addresses`
(`chain:base/quote`). The card header uses `start_label`, and the detail modal lists each market as `SOL/USDC · solana:So…/EPjF…`.
Tests: token-vs-address naming, a scanned path with names (keys untouched), and the DEX triangle's `start_label`/`addresses`.

### Names are capitalised by the FRONTEND; the triangular card shows the route (10 Dec)

Two display rules, both from his correction of the DEX cards (and his rule that the SERVER never capitalises — it sends the names as stored):
(1) a triangular card's header no longer repeats the start asset — it shows the **route**
(`Jupiter · SOL/USDC → WBTC/SOL → WBTC/USDC`), and the watches table's start-asset column is that route column
(`common/format.route(markets)`); (2) names are shown capitalised although the API returns them lower case — exchange names
(`jupiter` → `Jupiter`), kinds (`cex`/`dex` → `CEX`/`DEX`), market types (`spot`/`perp` → `Spot`/`Perp`) and chains
(`solana` → `Solana`). Everything lives in `common/format`: `title`, `kind`, `marketType`, `route`, and `polish(text)` for the
labels the SERVER builds (`bybit spot`, `buy bybit spot → sell binance spot`, `bybit BTC/USDT → …`) — `polish` capitalises the
lower-case words and leaves the route verbs and the market symbols alone. The label maps are `VocabularyLiterals.KIND_LABELS` /
`TYPE_LABELS` / `LABEL_VERBS`. Applied to every card header, table cell, chart legend and select option that shows a name.
The backend stores and returns the raw names (no `BATextCase`, no capitalised labels), so stored event/report labels stay as written
and are only polished when drawn. Tests: layout fixtures keep lower-case labels (the assertion on the DEX form now expects the SHOWN
`Jupiter (Solana)`), and nothing in the backend suite changed.

### Steps (one concern each; status at the working tree)

**Done:** 20b (text modules under `literals/text/`), 21 (routes), 22 (icons), 23 (vocabulary), 24 (time), 25
(`DimensionLiterals.TABLE` — the six tables' widths and min widths), 26 (colours, counts, ratios), 26b (format +
byte-unit texts), 27 (API routes), 28 (CSS literals). **Done in 29 so far:** `strings.test.mjs` fixed (boxed-String
leaves) and the new `literals.test.mjs` scan; both pass from the tests image against the working tree; `tests/layout` **33 passed / 12 skipped** and the jsdom views/patch/socket tests pass against it too. Still to do once he orders it: rebuild the tests image (it carries only the 0.22.2 test files) and run the full suite + e2e from the clone.
**Platform exemption (narrowed by his correction):** only the browser's own API stays literal — HTML tag names, DOM
property and event names (`textContent`, `click`, `wheel`, `visibilitychange`, …), `typeof` results, CSS class names and
body classes (`non-admin`), and the `esc()` entity map. Everything the APP chooses is a literal: the `h()` prop protocol
(`DomLiterals.PROP_CLASS/TEXT/STYLE/PROP_HANDLER_PREFIX`) and the `Intl` option values the app picks
(`FormatLiterals.INTL_TWO_DIGIT/SHORT/NUMERIC`, `INTL_HOUR_MINUTE`, `INTL_MONTH_DAY`, `INTL_DATE_TIME`, and the
`digits()`/`maxDigits()` option builders). `literals.test.mjs` fails if `core/dom/build.js` compares quoted protocol names or
if `format.js` passes an inline Intl options object.

| step | what |
| --- | --- |
| 20b | move `messages/` and `components/<kind>/` under `literals/text/`; the barrel's paths and the modules' `TextGroup` import adjust; keys untouched |
| 21 | `literals/routes/RouteLiterals.js`: page ids, view ids, hrefs, `DEFAULT_VIEW`s, `LEGACY`, `MOVED_TO_ADMIN`, the `#` prefix; `app.js` and `pages/*/index.js` read it |
| 22 | `literals/icons/IconLiterals.js`: every glyph by role (`SEPARATOR`, `NONE`, `ELLIPSIS`, `DOT`, `CLOSE`, `ARROW`, `CARET_DOWN/RIGHT`, …), views repointed |
| 23 | `literals/vocabulary/VocabularyLiterals.js`: socket topics, `what` values, settings keys, websocket close codes |
| 24 | `literals/time/TimeLiterals.js`: every millisecond/second value, including the socket backoff constants and the chart's `minSpan` |
| 25 | `literals/dimensions/DimensionLiterals.js`: the six tables' widths / min widths as `TABLE.<table>.<column>` |
| 26 | `literals/colours/ColourLiterals.js` + `literals/counts/CountLiterals.js` + `literals/ratios/RatioLiterals.js`: series palette (axis/text colours read the CSS tokens), tick count and point threshold, y padding / zoom steps / jitter |
| 27 | `literals/routes/ApiRouteLiterals.js`: the 33 paths out of the `api/` modules, which keep the request logic |
| 28 | `css/literals.css` imported first in `main.css`: the ~10 structural values as custom properties, the 6 one-off colours into tokens, `--bp-*` declared with the media rules keeping the literal number |
| 29 | test pass: fix `tests/frontend/strings.test.mjs` (`leaves()` must treat `instanceof String` as a leaf, the `S.nav…` assertion is dead), add a literal scan (fail on a `px`/hex/route literal outside the owning module; `index.html` limited to the six bootstrap values), then jsdom + layout |

## 6. Rules that stay

- Everything runs in containers; the real stack is touched only when he says so.
- No literal in frontend code — text, id, route, icon, number or colour: the owning literals module comes first.
  `S` holds texts; identifiers, numbers and colours have their own modules under `literals/`.
- One home per value: CSS owns the layout numbers a stylesheet lays out, JS reads them with `getComputedStyle`; a value
  no stylesheet sees lives in a JS literals module.
- Language: English only; the structure allows another language later.

## 7. Small-screen sizing of the opportunity cards — fix plan (reported 13 Dec)

**Report:** at a ~400 px window the Cross-Exchange and Triangular opportunity cards are cut off on the right and the page
scrolls sideways; the cards ABOVE them (Watched pairs, Add an opportunity, the tables) are sized correctly.

**Measured, not guessed** (`tests/layout` fixtures, real Chromium of the tests image, working tree mounted, dashboard frame
pushed on the stubbed socket):

| viewport | `main` inner | `.opp-grid` box | card width | page `scrollWidth` |
| --- | --- | --- | --- | --- |
| 360 | 336 | 336 | **440** | **452** (scrolls 92 px) |
| 400 | 376 | 376 | **440** | **452** (scrolls 52 px) |
| 480 | 456 | 456 | 456 | 480 (fits) |
| 560 / 900 | 536 / 876 | same | same | fits |

The plain cards (`Watched pairs`, `Add an opportunity`) are exactly the container width at every one of those sizes
(336/376/456) — so the difference is the grid, not the cards. A sweep of every view at 360/380/400/480 px shows the
opportunities page is the ONLY one that scrolls sideways; `arbitrage/dashboard`, `history`, `pairs`, `live`, `reports` and all
`admin/*` fit at 360.

**Root cause (one line, verified):** `css/components/card.css:9`

```css
.opp-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(var(--opp-card-min), 1fr)); ... }
```

`minmax(440px, 1fr)` is a FLOOR of 440 px on the track, so below 440 px of content width the grid's column — and every card
in it — is 440 px wide while the grid box stays at the container width: the item overflows the page by `440 - innerW`
(452 px page against a 400 px window). `.live-grid` already does it right (`minmax(min(var(--live-panel-min),100%),1fr)`);
`.opp-grid` is the only grid in `css/` still written without the `min()` (grep: `card.css:9`).

**Why the suite stayed green:** `tests/layout/test_layout.py` asserts `page scrolls sideways` but only at 1680 and 1100 px,
where 440 px never overflows; and its `VIEWS` list still names the old hashes `arbitrage/watchlist` / `arbitrage/triangular`,
both of which alias to the same Cross-Exchange subtab — so the Triangular subtab was never opened by the layout run at all.

**The fix, in steps (one concern each, none until he names it):**

1. **The track floor** — `.opp-grid` becomes
   `repeat(auto-fill, minmax(min(var(--opp-card-min), 100%), 1fr))`. One rule, no breakpoint, `--opp-card-min: 440px` keeps
   its meaning as the two-column threshold. Expected after it: card = 336/376/456/876 at 360/400/480/900, two columns from
   inner ≈ 896 px up, `scrollWidth == clientWidth` at every width.
2. **The contents at 400, measured** — the same probe walks the mini-card rows (`opp-mini__path` ellipsis + `opp-mini__net`
   nowrap), the card header and the open detail modal (its `Markets` / hits tables live in `.table-wrap`): no element inside
   `main` may end past its content box except inside a `.table-wrap` / `.scroll-x`, and the two-column check at 1680 must not
   change. Report numbers plus a screenshot, not an impression.
3. **The guard** — `tests/layout/test_layout.py`: add widths 360 and 400 to the existing parameter set (the sideways check
   already exists there; the sweep above says every other view passes at those widths today) and replace the two alias
   entries in `VIEWS` with `arbitrage/opportunities` and `arbitrage/opportunities/triangular`, so the Triangular subtab is
   covered. A new guard `tests/layout/test_opp_grid.py`: at 360/400/480/900/1680 every `.opp-grid` card's right edge equals
   the grid's right edge (±1 px) and the column count is 1 below 896 px inner and 2 above — the test fails today and passes
   after step 1.
4. **Docs** — this section gets the measured before/after table, and `references/frontend.md` 'Small screens' gains one line
   naming `.opp-grid` as the pattern a NEW grid copies (`min()` inside every `minmax`).
5. **Ship** — frontend fix, so rebuild the FRONTEND image too (the tests image only carries the new test files); `compose up -d
   --force-recreate --no-deps frontend`, hard reload, then the 400 px window again. VERSION bump + full suite only when he
   orders the build.

**Not part of this fix:** the watched-pairs / add cards and every other page (they size correctly — measured); `--opp-card-min`
value (440 px stays); the modal's own width (`min(…, 100vw - 24px)` already).

### Built (13 Dec, in the 0.22.15 images)

| viewport | `main` inner | `.opp-grid` track | card | page `scrollWidth` |
| --- | --- | --- | --- | --- |
| 360 | 336 | 336 | 336 | 360 — fits |
| 400 | 376 | 376 | 376 | 400 — fits |
| 480 | 456 | 456 | 456 | 480 — fits |
| 1680 | 1632 | 3 × 533 | 533 | 1680 — fits |

Cost of the fix: one CSS line (`css/components/card.css:9`). Mini rows keep their ellipsis (`buy Binance Spot → sell Byb…`
beside the coloured bps), the detail-modal tables still scroll inside their own wrappers.

Guards: `tests/layout/test_opp_grid.py` **10 passed** on the working tree and **4 failed** (360/400, both subtabs, exactly
`452 > 360|400`) against the image's committed copy — the A/B proof. `tests/layout` **71 passed / 12 skipped** from the rebuilt
`basisarbitrager-tests:0.22.15` (33 before: 4 widths per view now, and the real `arbitrage/opportunities` routes instead of the
two aliases), jsdom **ALL OK**. `basisarbitrager-frontend:0.22.15` rebuilt and its `/srv/frontend/css/components/card.css` greps
the `min()`; his stack still runs `0.22.14`, so `cd docker && docker compose up -d` serves it. Not committed, no VERSION bump.


