# DEX markets and DEX arbitrage - plan (Solana now, EVM later)

Status: PLAN ONLY, nothing built. Read-only (quotes, no swaps). This plan comes FIRST: the triangular plan (`triangular-arbitrage-plan.md`) is built on the layers defined here (section 4). Goal: adding an EVM DEX, or any other quote source, later means writing one adapter folder and adding rows, not changing the model.

## 1. Today (what limits us)
- One DEX adapter, Jupiter (Solana, `lite-api.jup.ag` v1): `fetch` = price call + sell quote + buy quote (3 requests), `book` = ladder of quotes.
- A DEX market is `pair_markets.market_symbol` = base token MINT; the quote token comes from the setting `jupiter.quote_assets` (symbol -> mint:decimals) and must be a USD stable: buy-side size is `quote_usd x 10^decimals`, i.e. "1 quote unit = $1". So WETH/WBTC (token against token) cannot be priced correctly, and nothing is chain-aware.
- Costs: only a flat `fee_taker_bps` per market; no gas, no price impact in the gap; quotes have no expiry.

## 2. What the research showed (Jupiter Swap API v2, checked against the live API)
- `GET https://api.jup.ag/swap/v2/order?inputMint&outputMint&amount` without `taker` = quote only. Keyless: 0.5 requests/s (30/min), ONE bucket shared by every Jupiter endpoint (swap, price, tokens). Rate headers: `x-ratelimit-remaining/current/reset`.
- The response already carries `inUsdValue`, `outUsdValue`, `swapUsdValue`, `router` (Metis, JupiterZ RFQ, Dflow, OKX compete), `feeBps` (platform fee, already inside `outAmount`), `priceImpactPct`, `slippageBps`, `gasless`, `swapType`. So no separate price call is needed for sizing: 2 requests per market (sell quote + buy quote).
- Token against token works directly: WETH -> WBTC and back were quoted in one JupiterZ hop (bid 0.030859, ask 0.030915 BTC per ETH, ~18 bps spread at ~$140-230 size), the same number jup.ag shows.
- `/price/v3` (up to 50 mints per call) is only a fallback reference price when a quote lacks USD values.

**Decision: keyless for now, no API keys anywhere in this plan.** Consequence to accept: 0.5 requests/s = 5 requests per 10 s cycle = about 2 DEX markets per cycle (2 requests each). The scheduler already rotates stalest-first and shows deferred markets, so a few DEX pairs work, each refreshed every few cycles. Default `sched.jupiter.rps` = 0.5. Keys are a later, separate step (section 8).

## 3. Architecture (chain-agnostic, source-agnostic)
### 3.1 Tokens instead of a setting
New table `tokens` (id, chain, address, symbol, decimals, enabled, created_at; unique chain+address). Replaces the `jupiter.quote_assets` setting (migrated into rows). `pair_markets` get `base_token_id` and `quote_token_id` (nullable for CEX markets). The tokens belong to the MARKET, not the pair: WETH on Solana and WETH on Arbitrum are different tokens of the same pair. Admin > Tokens page: add a token by address; the adapter fills symbol and decimals and checks that it exists; delete confirms what cascades.

### 3.2 One exchange row = one venue on one chain
`exchanges` gets `chain` (`solana`, `ethereum`, `arbitrum`, `base`...; empty for CEX), `kind = dex` stays. "Jupiter" is one row (Solana); a future "uniswap on Arbitrum" is another row with its own api_base, request budget (`sched.<name>.*`) and settings. The existing per-exchange cards on Admin > Exchanges apply unchanged.

### 3.3 Universal source adapters
The engine never knows a venue by name; it asks an adapter for what it can do. Each adapter folder (`exchanges/<name>/adapter.py`, own settings, own tests on recorded HTTP) declares capabilities:
- `swap_quote`: `quote_swap(chain, token_in, token_out, amount_in) -> SwapQuote(amount_out, price_impact_bps, fee_bps, gas_usd, route, expires_ms, block, ts)`. For DEXes. Implemented by an aggregator-API adapter (Jupiter now; any EVM aggregator later) OR a pool-quoter adapter (an EVM router/quoter contract called through an RPC node, same signature). The engine cannot tell the difference.
- `bulk_book`: all symbols' best bid/ask in one call (CEX: Bybit tickers, Binance bookTicker; already built as `fetch_many`).
- `stream`: websocket quotes (CEX feeds, already built); DEX aggregators have none.
- optional: `describe_token(address)`, `catalog()` (symbols or tokens the venue lists).
A `DexExchange` base class (`exchanges/common/dex.py`) turns a `swap_quote` adapter into the existing interface: `fetch` (bid = sell base, ask = buy base, both at `dex.<exchange>.quote_usd`), `book` (ladder at `dex.<exchange>.ladder_usd`), `validate`. `calls_per_fetch` is declared by the adapter (Jupiter v2 = 2).
Which concrete source an adapter uses is named and justified to the user BEFORE it is wired in (existing rule). EVM candidates to check then: HTTP aggregator APIs (keyless ones only for now) and direct RPC quoters (need an RPC URL as the exchange's api_base).

### 3.4 Sizing without a "USD stable" assumption
Size is a USD amount (`dex.<exchange>.quote_usd`). Amount in = size / usd_price(token_in) in base units, for BOTH directions; the quote's own USD values (`inUsdValue`) or a price source give usd_price. Nothing assumes the quote token is $1.

### 3.5 Costs and honesty of the gap
- Gas: EVM quotes return a gas estimate; `gas_usd = gas_units x gas_price x native price`; net gap subtracts `gas_usd / size`. Solana: from the quote or a setting.
- Price impact and platform fee are inside the quoted amounts; the per-market fee stays 0 unless the venue charges outside the quote (shown for information).
- Not included, said on the dashboard: bridging/transfer time and cost, inventory on both sides, MEV.
- Quotes carry `expires_ms` and `block`; staleness is per exchange (`dex.<exchange>.max_quote_age_s`).

### 3.6 Streaming
DEX quotes are pulled (REST in the scheduler, `rest` badge). For EVM later a block subscription (`newHeads`) can trigger a refresh only when a new block arrived; pool-state logs can price a direct pool locally. Both later, separate.

## 4. Shared layers (the foundation triangular is built on)
1. **Asset key**: one node identity for graphs: `chain:address` for tokens, plain symbol for CEX assets.
2. **Edge**: a directed swap `from_asset -> to_asset` at a venue: (rate or out-for-in samples, fee_bps, gas_usd, max_in, ts, source ws|rest|quote). CEX top-of-book gives two edges per symbol (bid and ask side), a DEX quote gives an edge at the quoted size.
3. **QuoteBoard** (memory): latest edges per venue, fed by adapters through the scheduler as bulk or per-market tasks. DEX markets still also write quote history as today; the board itself never writes.
4. **Path evaluator** (pure function, no network, fully unit-testable): evaluates a cycle for a start amount, applies fees, gas, executable size, freshness (`max_quote_age_s`) and leg-timestamp skew, returns net bps and executable size. A cross-venue gap = 2-edge cycle (today's dashboard can move onto it), triangular on one CEX = 3-edge cycle, a DEX cycle = cycle of swap-quote edges.
5. **Scheduler**: unchanged principles (budget per exchange, stalest first, ws or rest); a bulk source is one task per exchange.

## 5. How to set two assets on the same DEX (e.g. WETH/WBTC on Jupiter)
Target flow after step A2 below:
1. Admin > Exchanges: the row `jupiter` (kind dex, chain solana, api base `https://api.jup.ag`).
2. Admin > Tokens: add the two tokens on that chain by address (adapter fills symbol and decimals): WETH `7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs`, WBTC `3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh` (both Portal-wrapped, see caveat).
3. Arbitrage > Pairs & markets > Add pair: base ETH, quote BTC (a pair has one base and one quote; the label is just a name).
4. On that pair "+ market": exchange `jupiter`, type `dex`, base token WETH, quote token WBTC (pickers list only tokens of the exchange's chain), fee 0. Validation quotes both directions at `dex.jupiter.validate_usd` and refuses if either has no route.
5. Add the CEX side to the same pair (Bybit or Binance ETHBTC spot) and put the pair on the watchlist with both exchanges ticked. The dashboard then shows the DEX bid/ask at the quote size next to the CEX book.
- The reverse (WBTC/WETH) is the same market read the other way (bid and ask swap places); no second market is needed.
- A second DEX or chain for the same pair = another market of the same pair with its own token ids.
- Caveat: Wormhole/Portal-wrapped ETH and BTC are not 1:1 with CEX ETH and BTC; a steady gap against the CEX is probably structural.
Until step A2 exists this cannot be done correctly (adding WBTC to `jupiter.quote_assets` passes validation but the buy side would be sized as if WBTC were $1).

## 6. Migration notes
- Migration 0007: `tokens`, `pair_markets.base_token_id/quote_token_id`, `exchanges.chain`. Existing Jupiter markets are converted (the mint becomes a token row, the quote asset from the old setting becomes a token row); settings `jupiter.quote_assets/quote_usd/ladder_usd/validate_usd` move to `dex.jupiter.*` (old overrides copied once); `jupiter.fetch_pause_s` is already gone.
- The backup/load format gains the new tables (configuration only, never quotes).

## 7. Order of work (DEX first, then triangular on top)
Phase A, DEX foundation
- A1. Jupiter adapter on `/swap/v2/order` keyless: `quote_swap`, USD values from the response, `calls_per_fetch = 2`, backoff that reads `x-ratelimit-reset`, `sched.jupiter.rps` = 0.5.
- A2. `tokens` table + Admin > Tokens + token pickers in the pairs UI + migrate `jupiter.quote_assets` (section 5 works).
- A3. `DexExchange` base, `chain` on exchanges, capabilities on adapters, `dex.<exchange>.*` settings.
- A4. Gas, expiry and price impact in the gap; dashboard columns for DEX rows (route, impact, gas).
Phase B, shared engine
- B1. Edge + QuoteBoard + asset key.
- B2. Path evaluator, tested without a network; the dashboard's cross-venue gap re-expressed on it (same numbers, regression test).
Phase C, triangular on top of B (`triangular-arbitrage-plan.md`)
- C0 (optional, any time, needs none of the above): the offline measurement script.
- C1.. catalog, triangle generator, CEX bulk source into the board, evaluation loop, UI.
Phase D
- D1. DEX vs DEX on one chain and DEX cycles (same evaluator).
- D2. First EVM adapter after the source check (section 3.3).
Tests at each step (adapters on recorded HTTP, evaluator unit tests, jsdom, layout), containers, version.

## 8. Later, not now: API keys
Higher request limits and some EVM aggregators need keys. Not designed yet. When it comes: keys per exchange stored like account credentials (API and UI return key names only, never values), and the adapter reads one if present, otherwise stays keyless.

## 9. Decisions needed
1. Is the keyless limit (about 2 Jupiter markets per 10 s cycle) acceptable for phase A?
2. Drop Jupiter v1 (`lite-api.jup.ag`) once v2 works, or keep it as a second adapter? (Recommended: drop; one adapter per venue.)
3. EVM later: which chain first, and aggregator API or direct RPC quoter? (Not needed before phase D.)
4. Show gas as its own column or fold it into the net gap? (Recommended: both: column plus net after gas.)
