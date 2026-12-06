# Triangular arbitrage on one exchange - plan

Status: PLAN ONLY, nothing built. Read-only: a detector and monitor, no orders. Refreshed after the scheduler, batch quotes, websocket feeds and the ws/rest Source indicator were built. Shares the path evaluator with `dex-arbitrage-plan.md` (section 4 there).

## 1. What it is
Start with asset A, go through two other assets and come back to A on ONE exchange, e.g. USDT -> BTC -> ETH -> USDT:
1. buy BTC with USDT on BTC/USDT at the **ask**,
2. buy ETH with BTC on ETH/BTC at the **ask**,
3. sell ETH for USDT on ETH/USDT at the **bid**.

Result per 1 unit of A: `(1 / ask1) * (1 / ask2) * bid3 * (1 - f)^3`; net = result - 1 in bps. Three taker fees (10 bps spot = 30 bps hurdle) before slippage.

Expectation: on liquid majors bots close triangles in milliseconds, nets are almost always negative after three fees. A valid outcome of this project is "measured, none found". Value: seeing how often and how long a positive net appears, finding illiquid triangles where it does, and reusing the engine for cycles that cross venues (see the DEX plan).

## 2. What already exists and is reused
- Scheduler: registry (stream | rest per market), per-exchange request budget, stalest-first queue, parallel runners, one transaction per runner.
- Batch quotes: Bybit `/v5/market/tickers` and Binance `bookTicker` answer every symbol in ONE request (`fetch_many`).
- Websocket feeds: `Conn` per (exchange, group, chunk), `LiveStore`, reconnect, staleness (`feed.stale_s`), per-venue limits as settings.
- Quote age limit (`collector.max_quote_age_s`), the ws/rest Source indicator, fees per market (`fee_taker_bps`).

## 3. The decision that shapes everything: do NOT model legs as pair_markets
A pair market is a hand-managed row (Pairs & markets page, watchlist). Thousands of triangles would need thousands of generated pairs, markets and watch rows: they would flood those pages and the per-market scheduler (one registry record and one DB row per quote per cycle: far too much history for a screen that only cares about hits).

Instead, a separate lightweight path next to the pair world:
- **Symbol catalog** (`exchange_symbols`: exchange, symbol, base, quote, status, price tick, lot step, min qty, min notional), refreshed daily.
- **QuoteBoard** (memory only): latest bid/ask/sizes per (exchange, symbol) + timestamp + source (ws | rest). Fed by ONE bulk source per exchange: Binance `!bookTicker` (single stream, all symbols), or the batch REST call. The scheduler treats the bulk source as one task (one budget unit, one registry record per exchange board), not as thousands of markets.
- **Triangle set** (memory, rebuilt from the catalog + settings): all closed loops over the chosen start assets.
- **Evaluator** (pure function over the board): net bps and executable size per triangle. Thousands of triangles cost milliseconds; the limit is data freshness, not CPU.
- **Persistence**: only hits above a threshold, as windows (first seen, last seen, best net); nothing for non-hits. Bounded by retention days like quote history.

## 4. Data sources by exchange
- Binance spot: `!bookTicker` stream (one connection, all symbols) = real detection. REST `bookTicker` (no symbol) = screening every cycle.
- Bybit spot: no all-symbol stream; per-symbol `orderbook.1.<SYM>` limited by `feed.bybit.max_streams`, so start with REST tickers and subscribe only the symbols of triangles that screened close to positive.
- Depth (stage 2, hits only): top levels via the existing `BookConn` (Bybit orderbook.50 / Binance depth20) or REST; the net at the real fill size replaces the slippage guess.
- Freshness: each leg younger than `collector.max_quote_age_s` AND the three leg timestamps within `tri.max_leg_skew_ms`; otherwise the gap is one leg that moved.

## 5. Rules the evaluator must apply
- Fees: taker fee per leg (setting per exchange, the user's own tier/discount).
- Executable size: start amount `tri.start_amount`, capped by the smallest top-of-book size across the legs, rounded to each symbol's lot step, above min notional on every leg; otherwise "not executable" even when positive.
- Slippage buffer `tri.slippage_bps` per leg until stage-2 depth is available.
- Legs are not atomic: the figure is "gross opportunity at the quoted instant", never profit.

## 6. UI
Arbitrage > Triangular: table ranked by net bps (path, price and size per leg, net bps, executable size, oldest leg age, source per leg, "lasted N s"). Alerts on rising edge only. Settings on the Admin > Exchanges card of each exchange (new section "Triangular"), like the request budget and websocket limits.

## 7. Settings (DB, nothing in code)
`tri.enabled` (off), `tri.start_assets`, `tri.max_triangles`, `tri.min_volume_usd`, `tri.start_amount`, `tri.min_net_bps`, `tri.slippage_bps`, `tri.max_leg_skew_ms`, `tri.store_above_bps`, `tri.symbols_refresh_h`, per exchange the taker fee.

## 8. Order of work
0. Measurement first (no schema, no UI): a one-off script in a container pulls Binance REST `bookTicker` every few seconds for a few minutes and computes every triangle's net offline. Output: how many are ever positive after three fees, by how much, for how long. Build further only if it shows something.
1. `symbols()` adapter method + `exchange_symbols` table + refresh job.
2. Triangle generator + pure evaluator with tests (no network).
3. QuoteBoard + bulk source (REST first, Binance all-symbol stream second) as a scheduler task.
4. Evaluation loop, hit persistence (windows), settings.
5. UI tab + rising-edge alerts.
6. Stage-2 depth check.
7. Tests (backend, jsdom, layout), containers, version.

## 9. Decisions needed
1. Exchange first: Binance (all-symbol stream) or Bybit?
2. Start assets: USDT only, or USDT + USDC + BTC + ETH?
3. Detector only (recommended), or a later auto-trade switch (a separate plan: trade keys, order placement, partial fills)?
4. Is step 0 (offline measurement first) accepted?
5. Triangle count: everything above a volume floor, or a hand-picked list?
