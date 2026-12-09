import time

from ..common.BAEvmAggregator import EVM_CHAIN_IDS, BAEvmAggregator
from ..common.BAHttp import get_json
from ..common.BASwapQuote import BASwapQuote
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError
from ....common.constants.BARouteConstants import BARouteConstants
from ....common.constants.BADatabaseConstants import BADatabaseConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BAVelora(BAEvmAggregator):
    """BAVelora (formerly ParaSwap) aggregator (EVM): `GET {api_base}/prices?side=SELL` (api_base = https://api.paraswap.io), keyless, any chain by its id.
    The reply has `srcUSD`/`destUSD` (USD per whole token) and the gas in USD. The amount used is `destAmountAfterFee` (what the user keeps after the
    venue's default partner fee, about 1 bps; reported as fee_bps), else `destAmount`. The venue documents no keyless limit; 30 calls in 16 s gave no 429.
    Token symbol/decimals come from the venue's token list of the chain (`/tokens/<chain id>`, ~800 KB, read only when a token is added). Settings
    `dex.velora.*`, request budget `sched.velora.*`."""
    name = BAVocabularyConstants.VELORA
    chains = {c: i for c, i in EVM_CHAIN_IDS.items()}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> BASwapQuote | None:
        """None = no route (HTTP 4xx other than 429: invalid tokens, `ESTIMATED_LOSS_GREATER_THAN_MAX_IMPACT`, no liquidity). The venue reads the tokens'
        decimals itself and returns them."""
        r = self._get(api_base + BARouteConstants.External.BAVelora.PRICES, dict(srcToken=token_in, destToken=token_out, amount=amount_in, network=self._chain(chain), side=BAVocabularyConstants.SIDE_SELL))
        if r is None: return None
        d = r.json().get(BAFieldConstants.PRICE_ROUTE) or {}
        out = d.get(BAFieldConstants.DEST_AMOUNT_AFTER_FEE) or d.get(BAFieldConstants.DEST_AMOUNT)
        if not out or int(out) <= 0: return None
        gross = int(d.get(BAFieldConstants.DEST_AMOUNT) or out)
        usd = lambda k, amount, dec: float(d[k]) * amount / 10 ** int(d[dec]) if d.get(k) else None
        swaps = ((d.get(BAFieldConstants.BEST_ROUTE_JSON) or [{}])[0].get(BAVocabularyConstants.ROUTE_SWAPS) or [{}])[0].get(BAFieldConstants.SWAP_EXCHANGES) or [{}]
        return BASwapQuote(amount_in=int(d[BAFieldConstants.SRC_AMOUNT]), amount_out=int(out), in_usd=usd(BAFieldConstants.SRC_USD, int(d[BAFieldConstants.SRC_AMOUNT]), BAFieldConstants.SRC_DECIMALS), out_usd=usd(BAFieldConstants.DEST_USD, int(out), BAFieldConstants.DEST_DECIMALS),
                         fee_bps=round((1 - int(out) / gross) * 1e4, 2) if gross else None, router=BAVocabularyConstants.VELORA, swap_type=swaps[0].get(BAFieldConstants.EXCHANGE), ts=int(time.time() * 1000))

    def describe_token(self, api_base, address, chain=None):
        d = get_json(api_base + BARouteConstants.External.BAVelora.TOKENS + str(self._chain(chain)))
        tok = next((t for t in d.get(BADatabaseConstants.TABLE_TOKENS, []) if t.get(BAFieldConstants.ADDRESS, BAPatternConstants.EMPTY).lower() == address.lower()), None)
        if not tok: raise BABadRequestError(BAErrorsConstants.errors.velora.unlistedToken)
        return tok[BAFieldConstants.SYMBOL], int(tok[BAFieldConstants.DECIMALS])
