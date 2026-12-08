import time

from ..common.evm import EVM_CHAIN_IDS, EvmAggregator
from ..common.http import get_json
from ..common.swap import SwapQuote
from ....strings import T
from ....util.errors import BadRequest


class OpenOcean(EvmAggregator):
    """OpenOcean aggregator (EVM): `GET {api_base}/v4/{chain id}/quote` (api_base = https://open-api.openocean.finance), keyless. The reply carries the USD
    price of each token (`inToken.usd`, `outToken.usd`), a `price_impact` percentage and the gas units. Errors come as HTTP 200 with `code` != 200 in the body
    (a missing route and a transient failure look the same: both are 'no route' here). The venue is slow (~1.7 s per quote) and documents no keyless limit.
    Token symbol/decimals come from the chain's token list (`/v4/<id>/tokenList`, the venue's own ~700 majors only: a token it does not list cannot be added through it). Settings `dex.openocean.*`,
    request budget `sched.openocean.*`."""
    name = "openocean"
    chains = {c: i for c, i in EVM_CHAIN_IDS.items()}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> SwapQuote | None:
        r = self._get(f"{api_base}/v4/{self._chain(chain)}/quote", dict(inTokenAddress=token_in, outTokenAddress=token_out, amountDecimals=amount_in, gasPriceDecimals=10 ** 9))
        if r is None: return None
        body = r.json(); d = body.get("data") if body.get("code") == 200 else None
        if not d or not d.get("outAmount") or int(d["outAmount"]) <= 0: return None
        usd = lambda t, amount: float(d[t]["usd"]) * int(amount) / 10 ** int(d[t]["decimals"]) if (d.get(t) or {}).get("usd") else None
        impact = d.get("price_impact")                                                  # '-0.95%'
        return SwapQuote(amount_in=int(d["inAmount"]), amount_out=int(d["outAmount"]), in_usd=usd("inToken", d["inAmount"]), out_usd=usd("outToken", d["outAmount"]),
                         price_impact_bps=float(str(impact).strip("%")) * 100 if impact not in (None, "") else None, router="openocean", swap_type="aggregated", ts=int(time.time() * 1000))

    def describe_token(self, api_base, address, chain=None):
        d = get_json(f"{api_base}/v4/{self._chain(chain)}/tokenList")
        tok = next((t for t in d.get("data", []) if t.get("address", "").lower() == address.lower()), None)
        if not tok: raise BadRequest(T.errors.openocean.unlistedToken)
        return tok["symbol"], int(tok["decimals"])
