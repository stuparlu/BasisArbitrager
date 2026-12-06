# DEX markets and DEX arbitrage - plan (Solana now, EVM later)

Status: PLAN ONLY, nothing built. Read-only (quotes, no swaps). Goal of the architecture: adding an EVM DEX later means writing one adapter and adding rows, not changing the model.

## 1. Today (what limits us)
- One DEX adapter, Jupiter (Solana, `lite-api.jup.ag` v1): `fetch` = price call + sell quote + buy quote (3 requests), `book` = ladder of quotes.
- A DEX market is `pair_markets.market_symbol` = base token MINT; the quote token comes from the setting `jupiter.quote_assets` (symbol -> mint:decimals) and must be a USD stable: buy-side size is `quote_usd x 10^decimals`, i.e. "1 quote unit = $1". So WETH/WBTC (token against token) cannot be priced correctly, and nothing is chain-aware.
- Costs: only a flat `fee_taker_bps` per market; no gas, no price impact in the gap; quotes have no expiry.
- No place for per-exchange API keys (aggregators want keys); keys exist only per account.

## 2. What the research showed (Jupiter Swap API v2, checked against the live API)
- `GET https://api.jup.ag/swap/v2/order?inputMint&outputMint&amount` without `taker` = quote only. Keyless works at 0.5 req/s (30/min), shared by all Jupiter endpoints; free key 1/s, Developer 10/s, Launch 50/s, Pro 150/s per organisation (header `x-api-key`). Rate headers: `x-ratelimit-remaining/current/reset`.
- The response already carries `inUsdValue`, `outUsdValue`, `swapUsdValue`, `router` (Metis, JupiterZ RFQ, Dflow, OKX compete), `feeBps` (platform fee, already inside `outAmount`), `priceImpactPct`, `slippageBps`, `gasless`, `swapType`. So the separate `/price/v3` call is not needed for sizing: 2 requests per market (sell quote + buy quote).
- Token against token works directly: WETH -> WBTC and back were quoted in one JupiterZ hop (bid 0.030859, ask 0.030915 BTC per ETH, ~18 bps spread at ~$140-230 size). This is the same number jup.ag shows.
- `/price/v3` (up to 50 mints per call) stays useful as a reference price and for USD sizing when a quote lacks USD values.

## 3. Architecture (chain-agnostic)
### 3.1 Tokens instead of a setting
New table `tokens` (id, chain, address, symbol, decimals, enabled, created_at; unique chain+address). Replaces the `jupiter.quote_assets` setting (migrated into rows). DEX `pair_markets` get `base_token_id` and `quote_token_id` (nullable for CEX markets). Admin > Tokens page: add a token by address; the adapter fills symbol and decimals and verifies it exists; delete confirms what cascades. A pair can then be any token against any token (WETH/WBTC, SOL/USDC).

### 3.2 One exchange row = one venue on one chain
`exchanges` gets `chain` (e.g. `solana`, `ethereum`, `arbitrum`, `base`; empty for CEX) and keeps `kind = dex`. "Jupiter" is one row (Solana). "0x on Arbitrum" and "ParaSwap on Ethereum" would be separate rows, each with its own api_base, request budget (`sched.<name>.*`) and fee settings. Existing per-exchange cards on Admin > Exchanges apply unchanged.

### 3.3 `DexExchange` base class (`exchanges/common/dex.py`)
An adapter implements only:
- `quote_swap(chain, token_in, token_out, amount_in) -> SwapQuote(amount_out, price_impact_bps, fee_bps, gas_usd, route, expires_ms, block, ts)`;
- `describe_token(address) -> (symbol, decimals)` for validation and the Tokens page;
- `usd_price(token)` only if the quote has no USD values.
The base class builds `fetch` (bid from selling base, ask from buying base, both at `dex.<exchange>.quote_usd`), `book` (the ladder at the sizes of `dex.<exchange>.ladder_usd`) and `validate` on top of `quote_swap`. Jupiter's current `fetch/book/validate` become thin: `quote_swap` over `/swap/v2/order`. `calls_per_fetch` = 2.

### 3.4 Sizing without a "USD stable" assumption
Size is a USD amount (`dex.<exchange>.quote_usd`). Amount in = size / usd_price(token_in) in base units, for BOTH directions, using the quote's own USD values or a price source. Nothing assumes the quote token is $1.

### 3.5 Costs and honesty of the gap
- Gas: EVM quotes return a gas estimate; `gas_usd = gas_units x gas_price x native token price`. The net gap subtracts `gas_usd / size` (Solana: tiny, taken from the quote or a setting).
- Price impact and platform fee are already inside the quoted amounts; do not count the fee twice (show `feeBps` for information, per-market fee = 0 unless the venue charges outside the quote).
- Not included: bridging/transfer time and cost, inventory on both sides, MEV. The dashboard says so.
- Quotes carry `expires_ms` and `block`; staleness for DEX is per exchange (`dex.<exchange>.max_quote_age_s`), default shorter than the cycle for RFQ quotes.

### 3.6 Keys per exchange
Aggregators need keys. New table `exchange_keys(exchange_id, key, value)` with the same rules as account credentials: API and UI return key NAMES only, never values; keys live only in the database; Admin > Exchanges shows a collapsible "API keys" section per exchange. A key also raises the request budget (set `sched.<exchange>.rps` to the plan limit).

### 3.7 Streaming
DEX aggregators have no websocket (Jupiter RFQ quotes are pulled). They stay REST in the scheduler (`rest` badge). For EVM later, a block subscription (`newHeads`) can trigger refreshes only when a new block arrived, and pool-state logs can price a direct pool locally; both are later and separate.

### 3.8 EVM adapters (later, same interface)
Two kinds: (a) aggregator HTTP APIs (candidates to check before use: 0x, 1inch, ParaSwap, KyberSwap, Odos: which are keyless, rate limits, quote-only endpoints, gas fields); (b) direct pool quotes through an RPC node (`eth_call` to a quoter, batched with multicall) which needs an RPC URL as the exchange's api_base (a user-provided key if hosted). Each is an `exchanges/<name>/adapter.py` implementing `quote_swap`, with its own settings and tests on recorded HTTP. Which source is used must be named and justified before it is wired in.

## 4. DEX arbitrage kinds this enables
1. CEX vs DEX, same pair (today's dashboard, now with correct token-token and EVM pairs); indicative only (inventory/transfer).
2. DEX vs DEX, same chain (two aggregators or routers).
3. DEX cycles on one chain (A -> B -> C -> A through quotes): same path evaluator as triangular.

### Shared path evaluator (used by triangular and DEX)
A directed graph of swaps; each edge = (rate or amount function, fee_bps, gas_usd, max size, timestamp, source). A cross-venue gap is a 2-edge cycle, triangular is a 3-edge cycle on one venue, DEX cycles are cycles of quote edges. One pure function evaluates a cycle for a given start amount, applies the freshness and skew rules, and returns net bps and executable size. Build it once, test it without a network.

## 5. Order of work
1. Jupiter on `/swap/v2/order`: `quote_swap`, USD values from the response, `calls_per_fetch = 2`, 429/`x-ratelimit-reset` aware backoff, optional key. Keyless budget default 0.5/s with a clear note; keep v1 lite-api only as a fallback decision (open question 2).
2. `tokens` table + Admin > Tokens + migrate `jupiter.quote_assets`; `pair_markets.base_token_id/quote_token_id`; pairs UI uses token pickers for DEX markets.
3. `DexExchange` base + chain on exchanges + `dex.<exchange>.*` settings (quote_usd, ladder_usd, max_quote_age_s) moved off `jupiter.*`.
4. Gas and expiry in the gap and in the dashboard (extra columns for DEX rows: route, price impact, gas).
5. `exchange_keys` + UI.
6. Path evaluator (shared with triangular) and DEX-vs-DEX / cycles views.
7. First EVM adapter after the source check in 3.8.
8. Tests at each step (adapters on recorded HTTP, evaluator unit tests, jsdom, layout), containers, version.

## 6. Migration notes
- Migration 0007: `tokens`, `pair_markets.base_token_id/quote_token_id`, `exchanges.chain`, `exchange_keys`. Existing Jupiter markets are converted (their mint becomes a token row, the quote asset from the old setting becomes a token row); settings `jupiter.quote_assets`, `jupiter.quote_usd`, `jupiter.ladder_usd`, `jupiter.validate_usd` move to `dex.jupiter.*` (old overrides copied once).
- The backup/load format gains the new tables (configuration only, never quotes).

## 7. Decisions needed
1. Order: Jupiter v2 + tokens first (delivers WETH/WBTC), then triangular, or triangular first?
2. Jupiter API key available (1+ req/s) or stay keyless (0.5 req/s: about one market per 4 s)? Keep lite-api v1 as a fallback or drop it?
3. Which EVM chains and which source type (aggregator API vs direct RPC quoter) first?
4. Where does the user's RPC URL / key live: `exchange_keys` (proposed) or environment of the backend container?
5. Net gap for DEX rows: show gas separately or fold it into the net?
