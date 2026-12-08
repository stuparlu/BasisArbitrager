import time

from ..common.evm import EVM_CHAIN_IDS, EvmAggregator
from ..common.http import get_json
from ..common.swap import SwapQuote
from ....strings import T
from ....util.errors import BadRequest


class Velora(EvmAggregator):
    """Velora (formerly ParaSwap) aggregator (EVM): `GET {api_base}/prices?side=SELL` (api_base = https://api.paraswap.io), keyless, any chain by its id.
    The reply has `srcUSD`/`destUSD` (USD per whole token) and the gas in USD. The amount used is `destAmountAfterFee` (what the user keeps after the
    venue's default partner fee, about 1 bps; reported as fee_bps), else `destAmount`. The venue documents no keyless limit; 30 calls in 16 s gave no 429.
    Token symbol/decimals come from the venue's token list of the chain (`/tokens/<chain id>`, ~800 KB, read only when a token is added). Settings
    `dex.velora.*`, request budget `sched.velora.*`."""
    name = "velora"
    chains = {c: i for c, i in EVM_CHAIN_IDS.items()}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> SwapQuote | None:
        """None = no route (HTTP 4xx other than 429: invalid tokens, `ESTIMATED_LOSS_GREATER_THAN_MAX_IMPACT`, no liquidity). The venue reads the tokens'
        decimals itself and returns them."""
        r = self._get(f"{api_base}/prices", dict(srcToken=token_in, destToken=token_out, amount=amount_in, network=self._chain(chain), side="SELL"))
        if r is None: return None
        d = r.json().get("priceRoute") or {}
        out = d.get("destAmountAfterFee") or d.get("destAmount")
        if not out or int(out) <= 0: return None
        gross = int(d.get("destAmount") or out)
        usd = lambda k, amount, dec: float(d[k]) * amount / 10 ** int(d[dec]) if d.get(k) else None
        swaps = ((d.get("bestRoute") or [{}])[0].get("swaps") or [{}])[0].get("swapExchanges") or [{}]
        return SwapQuote(amount_in=int(d["srcAmount"]), amount_out=int(out), in_usd=usd("srcUSD", int(d["srcAmount"]), "srcDecimals"), out_usd=usd("destUSD", int(out), "destDecimals"),
                         fee_bps=round((1 - int(out) / gross) * 1e4, 2) if gross else None, router="velora", swap_type=swaps[0].get("exchange"), ts=int(time.time() * 1000))

    def describe_token(self, api_base, address, chain=None):
        d = get_json(f"{api_base}/tokens/{self._chain(chain)}")
        tok = next((t for t in d.get("tokens", []) if t.get("address", "").lower() == address.lower()), None)
        if not tok: raise BadRequest(T.errors.velora.unlistedToken)
        return tok["symbol"], int(tok["decimals"])
