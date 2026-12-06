# Triangular arbitrage on one exchange - plan

Status: PLAN ONLY, nothing built. Read-only: a detector and monitor, no orders. This plan is built ON the layers of `dex-arbitrage-plan.md` (section 4: asset key, Edge, QuoteBoard, path evaluator, universal adapter capabilities) and starts only after its phases A and B. Order: DEX foundation first, triangular second.

## 1. What it is
Start with asset A, go through two other assets and come back to A on ONE exchange, e.g. USDT -> BTC -> ETH -> USDT:
1. buy BTC with USDT on BTC/USDT at the **ask**,
2. buy ETH with BTC on ETH/BTC at the **ask**,
3. sell ETH for USDT on ETH/USDT at the **bid**.

Result per 1 unit of A: `(1 / ask1) * (1 / ask2) * bid3 * (1 - f)^3`; net = result - 1 in bps. Three taker fees (10 bps spot = 30 bps hurdle) before slippage. In the shared model this is a 3-edge cycle evaluated by the path evaluator; nothing here is special-cased.

Expectation: on liquid majors bots close triangles in milliseconds, nets are almost always negative after three fees. A valid outcome is "measured, none found". Value: seeing how often and how long a positive net appears, and finding illiquid triangles where it does.

## 2. What is reused (already built or built by the DEX plan)
- Built: scheduler (registry, per-exchange budget, stalest-first, parallel runners), batch quotes (`fetch_many`: Bybit tickers, Binance bookTicker), websocket feeds (`Conn`, `LiveStore`, reconnect, staleness), `collector.max_quote_age_s`, ws/rest Source indicator.
- From the DEX plan: asset key, Edge, QuoteBoard, path evaluator, adapter capabilities (`bulk_book`, `stream`). Triangular adds a CEX source feeding the board and a generator of cycles; the evaluator is the same code the DEX cycles use.

## 3. Do NOT model legs as pair_markets
A pair market is a hand-managed row (Pairs & markets page, watchlist). Thousands of triangles would need thousands of generated pairs, markets and watch rows, flooding those pages and the per-market scheduler (a registry record and a history row per quote per cycle). Instead, next to the pair world:
- **Symbol catalog** (`exchange_symbols`: exchange, symbol, base, quote, status, price tick, lot step, min qty, min notional), refreshed daily; the adapter's optional `catalog()` capability.
- **QuoteBoard** (memory): edges of the exchange from ONE bulk source per exchange (Binance `!bookTicker` stream, or the batch REST call). One scheduler task and one registry record per exchange board, not per symbol.
- **Triangle set** (memory): all closed loops over the chosen start assets, rebuilt from the catalog + settings.
- **Persistence**: only hits above a threshold, as windows (first seen, last seen, best net); nothing for non-hits; bounded by retention days.

## 4. Data sources by exchange
- Binance spot: `!bookTicker` (one connection, all symbols) = real detection; REST `bookTicker` (no symbol) = screening each cycle.
- Bybit spot: no all-symbol stream; REST tickers for screening, and per-symbol `orderbook.1.<SYM>` only for triangles that screened close (limited by `feed.bybit.max_streams`).
- Depth (stage 2, hits only): the existing `BookConn` or REST; the net at the real fill size replaces the slippage guess.
- Freshness: each leg younger than `collector.max_quote_age_s` AND leg timestamps within `tri.max_leg_skew_ms` (evaluator rule shared with DEX cycles).

## 5. Rules the evaluator applies to triangles
- Taker fee per leg (setting per exchange, the user's own tier).
- Executable size: `tri.start_amount`, capped by the smallest top-of-book size, rounded to each symbol's lot step, above min notional on every leg; otherwise "not executable" even when positive.
- Slippage buffer `tri.slippage_bps` per leg until stage-2 depth exists.
- Legs are not atomic: the figure is "gross opportunity at the quoted instant", never profit.

## 6. UI
Arbitrage > Triangular: table ranked by net bps (path, price and size per leg, net bps, executable size, oldest leg age, source per leg, "lasted N s"). Alerts on rising edge only. Settings in a "Triangular" section of the exchange's card on Admin > Exchanges.

## 7. Settings (DB)
`tri.enabled` (off), `tri.start_assets`, `tri.max_triangles`, `tri.min_volume_usd`, `tri.start_amount`, `tri.min_net_bps`, `tri.slippage_bps`, `tri.max_leg_skew_ms`, `tri.store_above_bps`, `tri.symbols_refresh_h`, per exchange the taker fee.

## 8. Order of work
Prerequisite: DEX plan phases A and B.
- C0 (optional, can run any time, needs none of the above): a one-off script in a container pulls Binance REST `bookTicker` every few seconds for a few minutes and computes every triangle's net offline: how many are ever positive after three fees, by how much, for how long. Build C1+ only if it shows something.
- C1. `catalog()` for Binance/Bybit + `exchange_symbols` + refresh job.
- C2. Triangle generator (cycles over the start assets, caps by volume and count).
- C3. CEX bulk source into the QuoteBoard as a scheduler task (REST first, Binance all-symbol stream second).
- C4. Evaluation loop on the shared path evaluator, hit windows, settings.
- C5. UI tab + rising-edge alerts.
- C6. Stage-2 depth check.
- Tests (generator, evaluation on recorded boards, jsdom, layout), containers, version.

## 9. Decisions needed (after the DEX phases)
1. Exchange first: Binance (all-symbol stream) or Bybit?
2. Start assets: USDT only, or USDT + USDC + BTC + ETH?
3. Detector only (recommended), or a later auto-trade switch (separate plan: trade keys, orders, partial fills)?
4. Run the offline measurement C0 before C1?
5. Triangle count: everything above a volume floor, or a hand-picked list?
