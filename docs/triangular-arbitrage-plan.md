# Triangular arbitrage on one exchange - plan

Status: PLAN ONLY, nothing built. The app stays read-only toward exchanges (no orders); this is a detector and monitor.

## 1. What it is
Start with asset A, trade it through two other assets and come back to A on ONE exchange, e.g. USDT -> BTC -> ETH -> USDT:
1. buy BTC with USDT on BTC/USDT at the **ask**,
2. buy ETH with BTC on ETH/BTC at the **ask**,
3. sell ETH for USDT on ETH/USDT at the **bid**.

Result per 1 unit of A: `(1 / ask1) * (1 / ask2) * bid3 * (1 - f)^3`, net gap = result - 1, in bps. Each leg is a buy (pay ask) or a sell (receive bid); a sell leg multiplies by the bid, a buy leg divides by the ask. `f` = taker fee per leg (3 legs = 3 fees: with 10 bps spot fees the hurdle is 30 bps before slippage).

Honest expectation (same as the CEX-CEX scan in market-scan.md): on liquid majors triangles are closed by bots within milliseconds, nets are almost always negative after 3 fees. The value of the feature is (a) seeing how often and how long a positive net appears, (b) finding illiquid triangles where it does, (c) the same engine later serves cross-exchange paths. Decide up front that "no positive nets found" is a valid result.

## 2. Fits the existing model
A triangle leg is a pair on one exchange, e.g. ETH/BTC on Binance. The three legs are three existing `pair_markets` rows of the same exchange (BTC/USDT, ETH/BTC, ETH/USDT). So quotes, the scheduler (registry, budgets, ws or REST), `max_quote_age_s`, fees (`fee_taker_bps` per market) and the Source indicator are reused as they are. New: the triangle itself (3 market ids + the direction of each leg) and the evaluator.

## 3. Data: the part that decides whether it works
- Opportunities last milliseconds to a few seconds. The 5-10 s REST cycle is only good for monitoring and learning, not for catching them. Real detection needs websocket data.
- Binance has one stream for ALL symbols (`!bookTicker`, best bid/ask of every symbol, a single connection). Bybit needs one subscription per symbol (`orderbook.1.<SYM>`, up to `feed.bybit.max_streams`). Start on Binance spot.
- REST fallback already exists: Bybit tickers and Binance bookTicker answer every symbol in one call (`fetch_many`), which is enough to screen thousands of triangles every cycle.
- Two-stage check: stage 1 screens every triangle with top-of-book prices from memory (microseconds each, thousands of triangles cost milliseconds: CPU is not the limit, data freshness is). Stage 2 only for triangles above a threshold: fetch depth (`orderbook` stream or REST) and compute what size really fills.
- Freshness rule: every leg must be younger than `collector.max_quote_age_s` AND the three leg timestamps must be within `tri.max_leg_skew_ms` of each other; otherwise the "gap" is just one leg that moved.

## 4. Model
- Exchange symbol catalog: new adapter method `symbols()` returns base, quote, status, price tick, lot step, min quantity, min notional (Binance `exchangeInfo`, Bybit `instruments-info`). Stored in a table `exchange_symbols` (refreshed daily, setting-controlled).
- Triangle generator: from the catalog, all closed loops over the chosen start assets (e.g. USDT, USDC, BTC, ETH). Limit the count with settings: start assets, quote assets allowed, minimum 24 h volume, `tri.max_triangles`.
- Table `triangles` (exchange_id, leg1/leg2/leg3 pair_market_id, side per leg, enabled) with a sidebar page under Arbitrage > Triangular. Open question below: generated rows vs the Pairs list (hundreds of auto-created pairs would flood Pairs & markets: needs a `managed` flag or a separate lightweight store).
- Evaluator: pure function `triangle_net_bps(legs, fees, size)` taking quotes, fees, symbol filters. Unit-testable without a network.
- History: store only evaluations above a threshold (`tri.store_above_bps`), with duration windows (first seen, last seen), not every tick. Reuse the availability-windows idea of Reports.

## 5. Rules the evaluator must apply (or the numbers lie)
- Fees: 3 x taker fee per leg from the market's `fee_taker_bps` (VIP tier, BNB discount are the user's own numbers).
- Executable size: start amount `tri.start_amount` (in the start asset) capped by the smallest top-of-book size across the legs, rounded to each symbol's lot step, must pass min notional on every leg; below that the triangle is "not executable" even if the gap is positive.
- Slippage buffer `tri.slippage_bps` per leg; depth ladder in stage 2 replaces it where depth is known.
- Legs are NOT atomic: price can move between leg 1 and leg 3. Show the number as "gross opportunity at the quoted instant", never as profit.

## 6. UI
- Arbitrage > Triangular tab: table ranked by net bps: path, per-leg price and size, net bps, executable size, age of the oldest leg, source per leg (ws/rest), "lasted N s".
- Alerts on rising edge only (net crosses `min net` upward), same rule as the dashboard alert from the Crypto Arby notes.
- Admin > Exchanges card gets a Triangular section for the per-exchange settings.

## 7. Settings (all in the DB, nothing in code)
`tri.enabled` (default off), `tri.start_assets`, `tri.max_triangles`, `tri.min_volume_usd`, `tri.start_amount`, `tri.min_net_bps`, `tri.slippage_bps`, `tri.max_leg_skew_ms`, `tri.store_above_bps`, `tri.symbols_refresh_h`.

## 8. Order of work
1. Decisions (section 9) and a one-off measurement: pull all Binance bookTicker snapshots for a minute and compute nets offline, to learn whether any triangle is ever positive after 3 fees before building anything permanent.
2. Symbol catalog (adapter method, table, refresh).
3. Generator + pure evaluator with tests.
4. Quotes: Binance `!bookTicker` all-symbol stream into the existing LiveStore; REST batch as fallback; leg-skew rule.
5. Triangles in the scheduler registry; evaluation each stream tick (throttled to `ws.push_hz`) or each cycle.
6. UI tab, alerts, history windows.
7. Stage 2 depth check.
8. Tests (backend, jsdom, layout), containers.

## 9. Open questions
1. Which exchange first: Binance (one all-symbol stream) or Bybit?
2. Start assets: only USDT, or USDT + USDC + BTC + ETH?
3. Detector only (my recommendation), or also an optional auto-trade switch later (needs keys with trade rights, order placement, partial-fill handling: a separate plan)?
4. Auto-created pairs in the Pairs list, or a separate store for triangle legs?
5. How many triangles to watch (dozens by hand vs everything above a volume floor)?
6. Is step 1 (the one-off measurement) acceptable before the build?
