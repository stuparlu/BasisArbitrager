import time

from ..common.dex import DexExchange
from ..common.http import get_json
from ..common.swap import SwapQuote
from ....strings import T
from ....util.errors import BadRequest


class Jupiter(DexExchange):
    """Jupiter (Solana DEX): the `swap_quote` capability on ONE endpoint, `{api_base}/swap/v2/order` (keyless; no `taker` = a quote only, nothing is signed
    or sent). Its reply carries the USD value of both sides, which DexExchange uses to size quotes. `/tokens/v2/search` is called only when a token is
    added on Admin > Tokens (`describe_token`). Sizes and limits: settings `dex.jupiter.*`; request budget: `sched.jupiter.*`."""
    name = "jupiter"
    chains = {"solana": "solana"}

    def quote_swap(self, api_base, mint_in, mint_out, amount_in, chain=None) -> SwapQuote | None:
        """None = no route (HTTP 4xx other than 429, or no output amount: retrying will not help). 429/5xx are retried (DexExchange._get); on 429 the wait is
        read from the `x-ratelimit-reset` header (epoch seconds) when present, else the step backoff, and never longer than http.timeout_s."""
        r = self._get(f"{api_base}/swap/v2/order", dict(inputMint=mint_in, outputMint=mint_out, amount=amount_in))
        if r is None: return None
        d = r.json()
        if not d.get("outAmount") or int(d["outAmount"]) <= 0: return None
        return SwapQuote(
            amount_in=int(d["inAmount"]), amount_out=int(d["outAmount"]), in_usd=d.get("inUsdValue"), out_usd=d.get("outUsdValue"),
            price_impact_bps=float(d["priceImpactPct"]) * 1e4 if d.get("priceImpactPct") is not None else None, fee_bps=d.get("feeBps"),
            router=d.get("router"), swap_type=d.get("swapType"), gasless=d.get("gasless"), request_id=d.get("requestId"), ts=int(time.time() * 1000))

    def _wait(self, r, i, cap):
        step = self.setting("retry_backoff_s") * (i + 1)
        if r.status_code == 429:
            try: step = float(r.headers["x-ratelimit-reset"]) - time.time()
            except (KeyError, ValueError): pass
        return max(0.0, min(step, cap))

    def describe_token(self, api_base, address, chain=None):
        toks = {t["id"]: t for t in get_json(f"{api_base}/tokens/v2/search", query=address)}
        if address not in toks: raise BadRequest(T.errors.jupiter.unknownToken)
        return toks[address]["symbol"], int(toks[address]["decimals"])
