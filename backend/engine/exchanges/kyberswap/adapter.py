import time

from ..common.evm import EVM_CHAIN_IDS, EvmAggregator
from ..common.http import get_json
from ..common.swap import SwapQuote
from ....strings import T
from ....util.errors import BadRequest

TOKENS_API = "https://ks-setting.kyberswap.com/api/v1/tokens"       # KyberSwap's token list service (symbol, decimals); a second host than the quote API


class KyberSwap(EvmAggregator):
    """KyberSwap aggregator (EVM): `GET {api_base}/{chain}/api/v1/routes`, keyless (api_base = https://aggregator-api.kyberswap.com). The reply carries the USD
    value of both sides and the gas in USD; the venue limits 20 requests per 10 s (headers `x-ratelimit-*`, the wait of a 429 is `x-ratelimit-reset-after`).
    Token symbol/decimals come from `TOKENS_API` when a token is added on Admin > Tokens. Settings: `dex.kyberswap.*`, request budget `sched.kyberswap.*`."""
    name = "kyberswap"
    chains = {"ethereum": "ethereum", "arbitrum": "arbitrum", "base": "base", "bsc": "bsc", "polygon": "polygon"}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> SwapQuote | None:
        """None = no route (any 4xx other than 429: token not found, route not found, amount over the maximum)."""
        r = self._get(f"{api_base}/{self._chain(chain)}/api/v1/routes", dict(tokenIn=token_in, tokenOut=token_out, amountIn=amount_in))
        if r is None: return None
        d = ((r.json().get("data") or {}).get("routeSummary")) or {}
        if not d.get("amountOut") or int(d["amountOut"]) <= 0: return None
        usd = lambda k: float(d[k]) if d.get(k) not in (None, "") else None
        return SwapQuote(amount_in=int(d["amountIn"]), amount_out=int(d["amountOut"]), in_usd=usd("amountInUsd"), out_usd=usd("amountOutUsd"),
                         router="kyberswap", swap_type="aggregated", ts=int(time.time() * 1000))

    def _wait(self, r, i, cap):
        step = self.setting("retry_backoff_s") * (i + 1)
        if r.status_code == 429:
            try: step = float(r.headers["x-ratelimit-reset-after"])
            except (KeyError, ValueError): pass
        return max(0.0, min(step, cap))

    def describe_token(self, api_base, address, chain=None):
        self._chain(chain)
        d = get_json(TOKENS_API, chainIds=EVM_CHAIN_IDS[chain], query=address.lower())          # `ids=` answers the chain's native coin first, `query=` finds the address
        tok = next((t for t in (d.get("data") or {}).get("tokens", []) if t.get("address", "").lower() == address.lower()), None)
        if not tok: raise BadRequest(T.errors.kyberswap.unknownToken)
        return tok["symbol"], int(tok["decimals"])
