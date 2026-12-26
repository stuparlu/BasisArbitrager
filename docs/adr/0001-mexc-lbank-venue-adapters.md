# ADR 0001 — MEXC and LBank join as spot-only CEX adapters; LBank on V3 with a POST transport

## Status

Accepted (26 Dec 2026). Implemented by the task tree `docs/tasks/` (track `exchanges/`, tasks 01–07).

## Context

BasisArbitrager has three venue adapters — `binance` (spot), `bybit` (spot + perp), `jupiter` (DEX) — all of them
spoken to through `BARestEngine`, which only does `requests.get` with query parameters (`get_json`), plus one
hand-signed Bybit GET whose signature covers a fixed query string. Requested: make MEXC and LBank work the same way.

What the venues actually require (probed 26 Dec 2026, see `docs/tasks/README.md` for the verified table):

- **MEXC Spot V3** (`https://api.mexc.com`) is Binance-shaped: GET, query, `/api/v3/…`, no key for market data. Its
  `/api/v3/ticker/bookTicker` takes one `symbol` or none — with none it returns every symbol (152 KB) — and its
  `symbols=` parameter is ignored, so Binance's symbol-list batching cannot be copied. IP-weighted endpoints share
  300 weight per 10 s (bookTicker 10, depth 3, exchangeInfo 25).
- **LBank**: the linked `lbank.com/docs` (V2) page states V2 is deprecated in January 2027 and unmaintained, and
  that accounts registered on/after 22 Dec 2026 are V3. V3 (`https://openapi.lbank.com`) is **POST + JSON body**,
  requires header `ex-timestamp` (Unix **nanoseconds**) even on public market data, answers
  `{code, message, data}` with `code: 200`, and names spot symbols `btc_usdt`. V2's ticker carries no bid/ask at all.
- Neither venue documents a demo host; neither documents a sandbox for market data.

## Decision

1. **Spot only for both.** MEXC's linked docs are Spot V3; LBank linear/perp (`category: "linear"`) is out of scope.
   Both adapters mirror `BABinance`: `spotOnly` on `fetch`/`book`, `marketsSpotOnly` on `validate`.
2. **LBank targets V3 only**, not V2 — V2 dies within weeks of this work and cannot even supply bid/ask.
3. **`BARestEngine` grows `post()` / `post_json()` and `headers` on `get_json()`** instead of letting the LBank
   adapter call `requests` itself. Only the private wallet-balance GET is signed and it is a GET, so no request body
   is ever signed; `requests` may serialise the JSON bodies of the public POSTs.
4. **Batch = one request per venue group, with each venue's own shape**: MEXC = no-symbol bookTicker array;
   LBank = `POST /api/v3/market/tickers` with up to 100 symbols per request (chunked), one parser shared with
   `fetch` (so `tickers-full`'s short keys are not used).
5. **Both venues get `check_account`** (MEXC signed `GET /api/v3/account`, LBank signed `GET
   /api/v3/account/wallet-balance?category=spot`), always against the live host since no demo exists; one new
   success sentence reports the USDT balance instead of "equity".
6. **Per-venue rate settings** land in the existing registry: `sched.mexc.rps` 2.0 / `.concurrent` 2 (3 rps ceiling
   from the weight budget) and `sched.lbank.rps` 4.0 / `.concurrent` 2 (10 rps/IP).
7. **No schema change, no new entity, no UI change**: an exchange is a row (name `mexc`/`lbank`, kind `cex`,
   api_base as above), a market is a row with the venue symbol; fees stay per market.

## Consequences

- `BARestEngine` is the only `requests` caller still, but the test seam `Net` must now patch `requests.post` too, and
  the adapter test file's registry assertion lists five venues — both are part of the same task tree.
- Adding a venue that requires headers but no POST (MEXC's signed call) reuses `get_json(url, headers=…)`; a venue
  needing a signed POST (LBank order placement, never in this read-only app) would need body-exact signing and a new
  `post` variant — deliberately not built.
- MEXC's all-symbols bookTicker makes a single watched market cost a 152 KB download only if it is the sole market
  of the group; a group of one takes the single-symbol call instead.
- LBank symbol case (`btc_usdt`) contradicts one doc example (`BTCUSDT`); the admin types what the venue prints and
  `validate` is the arbiter. The server never case-fixes symbols.
- Paused/halted pairs are accepted by `validate` (existence only) and error per collector cycle, exactly as Binance
  behaves today.
- The docs (`plan.md`, three layer diagrams, two new venue diagrams) are updated by tasks 06–07, so they list five
  venues only once the code does.
