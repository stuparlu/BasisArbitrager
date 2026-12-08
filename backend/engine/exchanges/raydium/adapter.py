import time

from ..common.dex import DexExchange
from ..common.http import get_json
from ..common.swap import SwapQuote
from ....strings import T
from ....util.errors import BadRequest, Upstream

DATA_BASE = "https://api-v3.raydium.io"      # Raydium's token metadata and prices live on a second host than its quote service (the exchange row's api_base)


class Raydium(DexExchange):
    """Raydium (Solana AMM and CLMM pools): the `swap_quote` capability on `{api_base}/compute/swap-base-in` (api_base = https://transaction-v1.raydium.io,
    keyless, quotes Raydium's own pools only). The reply carries no USD values, so token prices come from `DATA_BASE/mint/price` (`token_prices`, refreshed
    every dex.raydium.price_max_age_s) and token symbol/decimals from `DATA_BASE/mint/ids` (`describe_token`, only when a token is added on Admin > Tokens).
    Sizes and limits: settings `dex.raydium.*`; request budget: `sched.raydium.*`."""
    name = "raydium"
    quote_has_usd = False
    chains = {"solana": "solana"}

    def quote_swap(self, api_base, mint_in, mint_out, amount_in, chain=None) -> SwapQuote | None:
        """None = no route (HTTP 4xx other than 429, an unsuccessful answer or no output amount). 429/5xx are retried (DexExchange._get)."""
        r = self._get(f"{api_base}/compute/swap-base-in", dict(inputMint=mint_in, outputMint=mint_out, amount=amount_in, slippageBps=0, txVersion="V0"))
        if r is None: return None
        body = r.json()
        d = body.get("data") if body.get("success") else None
        if not d or not d.get("outputAmount") or int(d["outputAmount"]) <= 0: return None
        impact = d.get("priceImpactPct")                                              # a percentage (0.02 = 0.02 % = 2 bps)
        hops = len(d.get("routePlan") or [])
        return SwapQuote(amount_in=int(d["inputAmount"]), amount_out=int(d["outputAmount"]), price_impact_bps=float(impact) * 100 if impact is not None else None,
                         router="raydium", swap_type=f"{hops} hop{'s' if hops != 1 else ''}", ts=int(time.time() * 1000))

    def token_prices(self, addresses):
        d = get_json(f"{DATA_BASE}/mint/price", mints=",".join(addresses))
        if not d.get("success"): raise Upstream(T.errors.raydium.priceRefused)
        return {a: float(v) for a, v in (d.get("data") or {}).items() if v}

    def describe_token(self, api_base, address, chain=None):
        d = get_json(f"{DATA_BASE}/mint/ids", mints=address)
        tok = next((t for t in (d.get("data") or []) if t and t.get("address") == address), None)
        if not tok: raise BadRequest(T.errors.raydium.unknownToken)
        return tok["symbol"], int(tok["decimals"])
