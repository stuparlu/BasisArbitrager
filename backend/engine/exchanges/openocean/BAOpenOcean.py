import time

from ..common.BAEvmAggregator import EVM_CHAIN_IDS, BAEvmAggregator
from ..common.BAHttp import get_json
from ..common.BASwapQuote import BASwapQuote
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError
from ....common.constants.BARouteConstants import BARouteConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BAOpenOcean(BAEvmAggregator):
    """BAOpenOcean aggregator (EVM): `GET {api_base}/v4/{chain id}/quote` (api_base = https://open-api.openocean.finance), keyless. The reply carries the USD
    price of each token (`inToken.usd`, `outToken.usd`), a `price_impact` percentage and the gas units. Errors come as HTTP 200 with `code` != 200 in the body
    (a missing route and a transient failure look the same: both are 'no route' here). The venue is slow (~1.7 s per quote) and documents no keyless limit.
    Token symbol/decimals come from the chain's token list (`/v4/<id>/tokenList`, the venue's own ~700 majors only: a token it does not list cannot be added through it). Settings `dex.openocean.*`,
    request budget `sched.openocean.*`."""
    name = BAVocabularyConstants.OPENOCEAN
    chains = {c: i for c, i in EVM_CHAIN_IDS.items()}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> BASwapQuote | None:
        r = self._get(api_base + BARouteConstants.External.BAOpenOcean.V4 + str(self._chain(chain)) + BARouteConstants.External.BAOpenOcean.QUOTE, dict(inTokenAddress=token_in, outTokenAddress=token_out, amountDecimals=amount_in, gasPriceDecimals=10 ** 9))
        if r is None: return None
        body = r.json(); d = body.get(BAFieldConstants.DATA) if body.get(BAFieldConstants.CODE) == 200 else None
        if not d or not d.get(BAFieldConstants.OUT_AMOUNT) or int(d[BAFieldConstants.OUT_AMOUNT]) <= 0: return None
        usd = lambda t, amount: float(d[t][BAFieldConstants.USD]) * int(amount) / 10 ** int(d[t][BAFieldConstants.DECIMALS]) if (d.get(t) or {}).get(BAFieldConstants.USD) else None
        impact = d.get(BAFieldConstants.PRICE_IMPACT)                                                  # '-0.95%'
        return BASwapQuote(amount_in=int(d[BAFieldConstants.IN_AMOUNT]), amount_out=int(d[BAFieldConstants.OUT_AMOUNT]), in_usd=usd(BAFieldConstants.IN_TOKEN, d[BAFieldConstants.IN_AMOUNT]), out_usd=usd(BAFieldConstants.OUT_TOKEN, d[BAFieldConstants.OUT_AMOUNT]),
                         price_impact_bps=float(str(impact).strip(BAPatternConstants.PERCENT)) * 100 if impact not in (None, BAPatternConstants.EMPTY) else None, router=BAVocabularyConstants.OPENOCEAN, swap_type=BAVocabularyConstants.ROUTE_AGGREGATED, ts=int(time.time() * 1000))

    def describe_token(self, api_base, address, chain=None):
        d = get_json(api_base + BARouteConstants.External.BAOpenOcean.V4 + str(self._chain(chain)) + BARouteConstants.External.BAOpenOcean.TOKEN_LIST)
        tok = next((t for t in d.get(BAFieldConstants.DATA, []) if t.get(BAFieldConstants.ADDRESS, BAPatternConstants.EMPTY).lower() == address.lower()), None)
        if not tok: raise BABadRequestError(BAErrorsConstants.errors.openocean.unlistedToken)
        return tok[BAFieldConstants.SYMBOL], int(tok[BAFieldConstants.DECIMALS])
