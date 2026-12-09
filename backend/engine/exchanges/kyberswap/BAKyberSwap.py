import time

from ..common.BAEvmAggregator import EVM_CHAIN_IDS, BAEvmAggregator
from ..common.BAHttp import get_json
from ..common.BASwapQuote import BASwapQuote
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError
from ....common.constants.BARouteConstants import BARouteConstants
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BADatabaseConstants import BADatabaseConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAHttpConstants import BAHttpConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants

TOKENS_API = BAFieldConstants.HTTPS_KS_SETTING_KYBERSWAP_COM_API_V1_TOKENS       # BAKyberSwap's token list service (symbol, decimals); a second host than the quote API


class BAKyberSwap(BAEvmAggregator):
    """BAKyberSwap aggregator (EVM): `GET {api_base}/{chain}/api/v1/routes`, keyless (api_base = https://aggregator-api.kyberswap.com). The reply carries the USD
    value of both sides and the gas in USD; the venue limits 20 requests per 10 s (headers `x-ratelimit-*`, the wait of a 429 is `x-ratelimit-reset-after`).
    Token symbol/decimals come from `TOKENS_API` when a token is added on Admin > Tokens. Settings: `dex.kyberswap.*`, request budget `sched.kyberswap.*`."""
    name = BAVocabularyConstants.KYBERSWAP
    chains = {BAVocabularyConstants.CHAIN_ETHEREUM: BAVocabularyConstants.CHAIN_ETHEREUM, BAVocabularyConstants.CHAIN_ARBITRUM: BAVocabularyConstants.CHAIN_ARBITRUM, BAFieldConstants.BASE: BAFieldConstants.BASE, BAVocabularyConstants.CHAIN_BSC: BAVocabularyConstants.CHAIN_BSC, BAVocabularyConstants.CHAIN_POLYGON: BAVocabularyConstants.CHAIN_POLYGON}

    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> BASwapQuote | None:
        """None = no route (any 4xx other than 429: token not found, route not found, amount over the maximum)."""
        r = self._get(f"{api_base}{BAPatternConstants.SLASH}{self._chain(chain)}" + BARouteConstants.External.BAKyberSwap.ROUTES, dict(tokenIn=token_in, tokenOut=token_out, amountIn=amount_in))
        if r is None: return None
        d = ((r.json().get(BAFieldConstants.DATA) or {}).get(BAFieldConstants.ROUTE_SUMMARY)) or {}
        if not d.get(BAFieldConstants.AMOUNT_OUT) or int(d[BAFieldConstants.AMOUNT_OUT]) <= 0: return None
        usd = lambda k: float(d[k]) if d.get(k) not in (None, BAPatternConstants.EMPTY) else None
        return BASwapQuote(amount_in=int(d[BAFieldConstants.AMOUNT_IN]), amount_out=int(d[BAFieldConstants.AMOUNT_OUT]), in_usd=usd(BAFieldConstants.AMOUNT_IN_USD), out_usd=usd(BAFieldConstants.AMOUNT_OUT_USD),
                         router=BAVocabularyConstants.KYBERSWAP, swap_type=BAVocabularyConstants.ROUTE_AGGREGATED, ts=int(time.time() * 1000))

    def _wait(self, r, i, cap):
        step = self.setting(BASettingKeyConstants.DEX_RETRY_BACKOFF_S) * (i + 1)
        if r.status_code == 429:
            try: step = float(r.headers[BAHttpConstants.HEADER_RATE_LIMIT_RESET_AFTER])
            except (KeyError, ValueError): pass
        return max(0.0, min(step, cap))

    def describe_token(self, api_base, address, chain=None):
        self._chain(chain)
        d = get_json(TOKENS_API, chainIds=EVM_CHAIN_IDS[chain], query=address.lower())          # `ids=` answers the chain's native coin first, `query=` finds the address
        tok = next((t for t in (d.get(BAFieldConstants.DATA) or {}).get(BADatabaseConstants.TABLE_TOKENS, []) if t.get(BAFieldConstants.ADDRESS, BAPatternConstants.EMPTY).lower() == address.lower()), None)
        if not tok: raise BABadRequestError(BAErrorsConstants.errors.kyberswap.unknownToken)
        return tok[BAFieldConstants.SYMBOL], int(tok[BAFieldConstants.DECIMALS])
