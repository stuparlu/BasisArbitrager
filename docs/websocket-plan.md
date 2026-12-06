# WebSocket integration plan

Status: **phase 1 is BUILT** (browser <-> backend push, section 10 = what was decided and built; its 'no on/off, no polling' rule supersedes sections 4-5 where they differ). Phases 2-4 (exchange feeds, LiveStore, book from a stream) are still PLAN ONLY. Goal: cut latency from exchange to screen. Two independent legs:

1. **Exchange -> backend**: persistent public WebSocket feeds (Bybit, Binance) instead of one REST call per market per cycle.
2. **Backend -> browser**: one authenticated WebSocket per tab that pushes changes instead of the 3 s polls.

The database leg is untouched (UNIX socket, already fast).

## 1. Where the time goes today

| Stage | Now | Note |
|---|---|---|
| Exchange -> backend | REST, sequential-ish per market, cycle = interval + fetch (~13 s at 10 s) | the real bottleneck |
| Backend -> DB | `save_quote` once per cycle per market | fine |
| Backend -> browser | browser polls `/api/dashboard`, `/api/state`, live book every 3 s (15 s DEX) | adds up to 3 s + a full recompute per poll |

Consequence: leg 2 alone only removes the poll delay; the data is still up to ~13 s old. Leg 1 is where the gain is. Do both, leg 1 first for value, leg 2 first for risk (it is smaller).

## 2. Which exchanges can stream

| Exchange | WS | Use |
|---|---|---|
| Bybit (spot, linear perp) | yes, public v5: `wss://stream.bybit.com/v5/public/{spot,linear}`, topic `orderbook.1.<SYMBOL>` (best bid/ask), `orderbook.50.<SYMBOL>` (live book view); client `{"op":"ping"}` every ~20 s | quotes + live book |
| Binance (spot) | yes: `wss://stream.binance.com:9443/stream?streams=<sym>@bookTicker/...` (lowercase symbols); partial depth `<sym>@depth20@100ms` for the live book (no snapshot/diff sync needed) | quotes + live book |
| Jupiter | none (quote API only) | stays REST polling, own interval, same store |

Facts to verify against the exchange docs before coding (limits change): Bybit per-request arg limit and connection rate per IP, Binance 24 h forced disconnect, max streams per connection, incoming message rate. Public data uses mainnet hosts even for demo accounts (as REST does now). The Bybit demo order/account API is not part of this plan.

## 3. Target architecture

```
Bybit WS --\
Binance WS -+--> engine/feeds (asyncio tasks) --> LiveStore (in memory: market_id -> bid, ask, depth, ts)
Jupiter REST poll -/                                 |            |
                                                     |            +--> Hub --> /api/ws --> browsers
                                          Collector thread (every interval_s): snapshot LiveStore -> save_quote (history, unchanged retention)
```

Decisions:

- **History stays sampled** at `collector.interval_s`, not per tick (bounded size is a project rule; ticks would grow `quote_history` by orders of magnitude). The collector stops fetching and instead snapshots the LiveStore; markets without a fresh stream value fall back to the existing REST `fetch`. So WS is an accelerator with a REST safety net, never the only path.
- **Feeds run on the app event loop** (started in lifespan next to `collector.start()`, cancelled on shutdown). Everything blocking (repository calls, `watch_view`) goes through `run_in_threadpool`, never directly on the loop. The collector thread keeps being the only DB writer.
- **One process only**: LiveStore and Hub are in memory, so uvicorn must keep a single worker (it does now). State this in `docs/` and docker.md; scaling out would need a broker and is out of scope.
- **Library**: `websockets` (asyncio client for the feeds; also lets uvicorn serve `/api/ws`). Add to `backend/requirements.txt` pinned like the others; rebuild the backend image.
- **Subscriptions follow the watchlist**: the set of markets to stream = `quotes.watched_markets()`. Recompute when a watchlist/pair/market/exchange changes (service layer calls `feeds.resync()`), plus a periodic safety resync. Only collector-on means feeds-on (same `collector.enabled` switch).

### On/off control and exchanges without websockets

Three independent switches, so WebSockets can be turned on and off at runtime without a restart, and an exchange that has none simply stays on REST:

| Switch | Where | Default | Effect |
|---|---|---|---|
| Exchange capability | adapter code: `streamable` (true for Bybit, Binance; false for Jupiter and any new adapter that does not implement streaming) | n/a, not editable | exposed like `fetcher` in `GET /api/exchanges`; the UI shows the toggle disabled with "no websocket" |
| Exchange feed on/off | new column `exchanges.stream_enabled` (0/1), migration 0006 in BOTH engine folders; edited on Admin > Exchanges (`PATCH /api/exchanges/{id}` `{stream_enabled}`) | off | that exchange streams (needs `streamable`); off = REST polling as today |
| Master switch | setting `feed.enabled` (bool, registry line, no migration), `POST /api/feeds` `{enabled}` mirroring `POST /api/collector`; toggle next to the collector switch | off | off closes every feed connection at once |

- **Effective** = `feed.enabled` AND `collector.enabled` AND `exchanges.stream_enabled` AND adapter `streamable` (AND exchange enabled). Computed in one function (`feeds.mode(exchange)` returns `off | unsupported | connecting | live | stale`) used by the supervisor, the collector and the API, so the three never disagree.
- **Reconcile, not restart**: the supervisor re-reads the switches on a short tick and on every write (service calls `feeds.resync()`): newly effective exchange -> open connection and subscribe; no longer effective -> unsubscribe, close, drop its LiveStore entries. Turning feeds off mid-run must leave the collector working: the next cycle falls back to `fetch` for those markets (same path as a stale feed), no gap in history.
- **Mixed setups are normal**: Bybit streaming, Binance and Jupiter on REST in the same cycle. The collector decides per market: fresh LiveStore entry from an effective feed -> snapshot, otherwise REST.
- **Persisted**: settings survive restarts (like `collector.enabled`); `stream_enabled` is a configuration column, so Backup/Load and the init dump carry it (`init/` and `repository/database.TABLES` get the column; old backups without it load as off).
- **Unknown capability stays safe**: a new exchange row has `stream_enabled` 0 and no adapter streaming; nothing connects until someone enables it. If an exchange rejects the connection repeatedly (limit, geo-block), the supervisor backs off, reports the error in `GET /api/state` (feeds block) and keeps REST running; it does NOT switch the setting off by itself.
- **UI**: Admin > Exchanges gets a "Websocket" column (switch / "not supported"); Admin > Overview shows feed status per exchange (off, unsupported, connecting, live + msgs/s, stale) and the master switch; Settings group "Live feed" holds `feed.enabled`.

### Adapter interface (engine/exchanges)

Optional capability, REST methods stay:

- `stream_url(markets)` / `subscribe_msgs(markets)` / `parse(message) -> [(market_id, quote)]` / `ping_msg` / `ping_every_s`.
- Pure parse functions (no I/O) so tests feed recorded messages.
- Order-book maintenance for Bybit `orderbook.N` (snapshot + delta, reset on `u == 1` or sequence gap, resubscribe on gap) lives in one small class, tested with planted sequences.
- Adapters without the capability (Jupiter) are polled by a generic loop at their own interval.

### Feed supervisor (engine/feeds)

- One connection per (exchange, market category); chunk subscriptions to the venue's limit.
- Reconnect with exponential backoff + jitter (settings `feed.reconnect_min_s`, `feed.reconnect_max_s`); Binance proactive reconnect before 24 h.
- Staleness: each store entry has `ts`; older than `feed.stale_s` counts as stale -> REST fallback in the collector, `stale: true` in what browsers see, error text in `collector.errors`.
- Status per feed (connected, last message ts, reconnects, messages/s) exposed in `GET /api/state` and shown in Admin > Overview next to adapter status.

## 4. Backend -> browser: `/api/ws`

One endpoint, one socket per tab, JSON text messages. REST endpoints stay (first load, history queries, fallback, curl, Swagger).

**Handshake / auth** (see `docs/auth.md`): cookie `th_session` is sent with the upgrade request. Reject with close code 4401 when not logged in, 4403 when password change is pending. Check the `Origin` header against `Host` (cross-site WebSocket hijacking). Re-validate the session every 60 s while open; logout, expiry, password change or user deletion closes the socket. A WS route does not use the `Depends` router guards of HTTP routers, so add a `deps.ws_user` and register the route in the route-inventory test.

**Client -> server**
```
{"op":"sub",  "topic":"dashboard"}                       # the caller's own watches (admin may add "user_id")
{"op":"sub",  "topic":"state"}                           # collector state, feed status
{"op":"sub",  "topic":"book", "market_id":12, "depth":20}
{"op":"unsub","topic":"book", "market_id":12}
{"op":"ping"}
```
Ownership is checked per subscription with `service.access` (PermissionError -> `{"op":"error", ...}`, socket stays open).

**Server -> client**
```
{"op":"dashboard", "watches":[...same shape as GET /api/dashboard...], "ts":...}   # only watches whose markets changed
{"op":"state",     ...same shape as GET /api/state...}
{"op":"book",      "market_id":12, "bids":[...], "asks":[...], "summary":{...}, "ts":...}
{"op":"pong"} / {"op":"error","message":"..."}
```
- **Coalescing**: LiveStore changes mark markets dirty; the Hub flushes at most `ws.push_hz` times per second (default 4) and recomputes (`dashboard.watch_view` logic, `route_net`) only for dirty watches. Latest value wins; no queue of old ticks.
- **Backpressure**: per-client bounded send queue; if full, drop the older state message (messages are full state, not deltas) and count it; a client that stays stuck for `ws.send_timeout_s` is closed.
- **Hidden tabs**: the client sends `unsub` when `document.hidden` and re-subs on show (same rule as polling today).
- Jupiter ladder books keep their 15 s cadence (a quote costs ~3 s): the Hub triggers them on demand, not per tick.

## 5. Frontend

- New `js/core/socket.js`: one shared connection (`wss` when the page is https), `subscribe(topic, params, handler)` returns an unsubscribe function; reconnect with backoff, resubscribe on reopen, ping/pong watchdog, `onUnauthorized` on 4401.
- `lifecycle.js` gets a sibling, e.g. `lifecycle.live(topic, params, handler)`; views call it in `show()` and the lifecycle unsubscribes in `hide()`, so "only the visible view is live" still holds.
- **Fallback**: while the socket is down (or the server answers `error: ws disabled`), views use the current `lifecycle.every(...)` polling unchanged. A small status dot ("live" / "polling") sits in the page header next to the collector status.
- Views: dashboard (push), live book (push, replaces the 3 s poll; DEX ladder keeps its own cadence), history view keeps `GET /api/history` but refetches when a `state` push shows a new `last_run_ms` (replaces polling `/api/state`), Admin > Overview/general collector status (push).
- Settings: `ui.poll_s` etc. remain the fallback intervals. New settings (registry, Admin > Settings group "Live feed"): `feed.enabled`, `feed.stale_s`, `feed.reconnect_min_s`, `feed.reconnect_max_s`, `ws.push_hz`, `ws.ping_s`, `ws.send_timeout_s`.

## 6. Docker / nginx (docker repo + app/backend/docker)

- nginx: add BEFORE the generic `/api/` regex location (the regex would otherwise swallow it):
  ```
  location ^~ /api/ws {
    proxy_pass http://unix:/run/basisarbitrager/backend.sock;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_read_timeout 3600s;  proxy_send_timeout 3600s;
    proxy_buffering off;
  }
  ```
- Backend image: `websockets` installed; container needs outbound 443 to the exchanges (already true for REST).
- No new ports, backend stays on its UNIX socket. Rebuild backend + recreate frontend (nginx config is in the docker repo, mounted); bump VERSION in all three `build.env` as usual.

## 7. Tests (no server started unless ordered)

- Pure units: Bybit/Binance parsers with recorded messages, Bybit snapshot+delta book with planted sequences (gap -> resubscribe), Hub coalescing and dirty-watch selection, backpressure drop, staleness -> REST fallback decision in the collector.
- Feed supervisor against a fake in-process WS server (asyncio) for reconnect/backoff/resubscribe; no network.
- `/api/ws` handler tested with fake socket objects calling the handler directly (starlette `TestClient` needs httpx, not installed): auth rejects (4401/4403/bad Origin), ownership error on foreign `user_id`, session revoked while open, unsub on hide.
- Route inventory test gets the new route; the suite stays green.
- jsdom: `socket.js` with a fake `WebSocket` class (reconnect, resubscribe, fallback to polling, hidden-tab unsub). Layout of the status dot checked with the existing no-server recipe.
- Real flows NOT coverable without a server: nginx upgrade headers, real Bybit/Binance connections. These need a scratch run when he orders testing.

## 8. Phases (each ends with a working app and green tests)

1. **Hub + `/api/ws` + `socket.js`**: DONE (0.13.0). Push-only browser, no polling; tested in containers (client, headless Chrome, jsdom).
2. **LiveStore + feeds for Bybit and Binance quotes**: DONE (0.14.0). Switches `feed.enabled` + `exchanges.stream_enabled`, all off by default; limits are `feed.<exchange>.*` settings; collector reads fresh streamed markets from memory, REST fallback on stale; Overview card + Exchanges column. Real streams verified on the real stack; UI covered by `tests/frontend/feeds.test.mjs` and `tests/e2e/test_ui.py` (live run pending a started stack).
3. **Live order book over WS**: DONE (0.15.0). `BookConn` per viewed market (`engine/feeds/book.py`), opened when somebody watches (the first request is answered over REST and registers the viewer), closed `feed.book_idle_s` (10 s) after the last one. Bybit `orderbook.50` (snapshot + deltas, `BookGap` on a missing update id reopens the connection, `u == 1` = fresh snapshot), Binance `<symbol>@depth20@100ms` (whole book each message). Same switches as the quote feeds (`feed.enabled`, the exchange's `stream_enabled`) plus `feed.<exchange>.max_books` (10). A request deeper than the stream (50 / 20), a stale or missing book, and Jupiter ladders use REST. A streamed book is re-read from memory every `1/ws.push_hz`; the reply carries `source: "stream"`. Tested with recorded-style messages and a fake connector; NOT yet seen against the real Bybit/Binance book streams (needs the stack up and `tests/e2e` with `TEST_ADMIN_PASSWORD`).
4. **Cleanup + docs**: DONE for what exists (no polling code left in the browser; skill and docs describe the container-only test flow, PostgreSQL only).

## 9. Decisions to confirm before phase 1

1. History stays at `interval_s` sampling (recommended) vs. store every tick (not recommended; size).
2. Phase 1 first (fast, small) or straight to phase 2.
3. WS library `websockets` (recommended; also serves uvicorn) vs. adding `aiohttp`.
4. Per-exchange toggle as a DB column `exchanges.stream_enabled` (recommended, needs migration 0006) vs. a settings list `feed.exchanges` (no migration, but not tied to the exchange row/UI).
5. Defaults all OFF (recommended): feeds do nothing until you switch them on.
6. The collector `interval_s` default (10 s) can stay or drop to ~2-5 s once quotes come from memory: more history rows per day, your call.

Out of scope: orders/auto-trade over the private WS, alerts, multi-process scaling, Jupiter streaming.


## 10. Revision: push-only browser (supersedes sections 4-5 where they differ)

Decided with the user:
- **No browser on/off switch and no polling fallback.** `ws.enabled`, close code 4503 and the `lifecycle.every` fallback do not exist. The socket is the only way live data reaches the browser. (Exchange-side `feed.enabled` / `exchanges.stream_enabled` from section 3 stay.)
- **Settings removed** (registry + Admin > Settings): `ui.poll_s`, `ui.live_poll_s`, `ui.live_dex_poll_s`, `ui.chart_refetch_s`, `ui.live_ticks_max` if unused afterwards. New: `ws.ping_s`, `ws.send_timeout_s`, `ws.recheck_s`; push cadence of books uses the existing `book.ttl_*`.
- **Snapshot on every subscribe**: the server answers `sub` with the full current state for that topic (page load, view switch, reconnect). Views do no initial REST fetch for live topics.
- **Disconnected state**: `socket.js` reconnects with backoff and the UI shows a visible "disconnected, reconnecting" banner (a dead upgrade through a proxy must not look like frozen data). Close 4401 = login page.
- **Topics**: `dashboard`, `state`, `book`, `changed`.
  - `book` is pushed from Phase 1: until the exchange feeds exist (phase 3) the Hub runs ONE shared loop per subscribed market (only while subscribed) calling the adapter every `book.ttl_orderbook_s` (`book.ttl_quotes_s` for Jupiter ladders) and pushes when the book changed. This is server-side polling, shared by all tabs; phase 3 replaces the loop with the stream.
  - `changed` (`{"op":"changed","what":"watchlist|pairs|markets|exchanges|accounts|settings|users"}`): sent by the service layer after every write; open views refetch that REST resource. Writes/actions (POST/PATCH/DELETE, login, reports) stay REST request/response.
- **History chart** stays a REST fetch of the window, triggered by a `state` push with a new `last_run_ms` (not a timer).
- **Age column**: every push carries server `now`; age = `now - fetched_at` + local time since receipt, redrawn by a 1 s local timer (not polling). It is NOT reset on receipt, otherwise a market whose fetch fails would look fresh.
