import time

from ..common.BADexExchange import BADexExchange
from ..common.BAHttp import get_json
from ..common.BASwapQuote import BASwapQuote
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError, BAUpstreamError
from ....common.constants.BARouteConstants import BARouteConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants

DATA_BASE = BAFieldConstants.HTTPS_API_V3_RAYDIUM_IO      # BARaydium's token metadata and prices live on a second host than its quote service (the exchange row's api_base)


class BARaydium(BADexExchange):
    """BARaydium (Solana AMM and CLMM pools): the `swap_quote` capability on `{api_base}/compute/swap-base-in` (api_base = https://transaction-v1.raydium.io,
    keyless, quotes BARaydium's own pools only). The reply carries no USD values, so token prices come from `DATA_BASE/mint/price` (`token_prices`, refreshed
    every dex.raydium.price_max_age_s) and token symbol/decimals from `DATA_BASE/mint/ids` (`describe_token`, only when a token is added on Admin > Tokens).
    Sizes and limits: settings `dex.raydium.*`; request budget: `sched.raydium.*`."""
    name = BAVocabularyConstants.RAYDIUM
    quote_has_usd = False
    chains = {BAVocabularyConstants.CHAIN_SOLANA: BAVocabularyConstants.CHAIN_SOLANA}

    def quote_swap(self, api_base, mint_in, mint_out, amount_in, chain=None) -> BASwapQuote | None:
        """None = no route (HTTP 4xx other than 429, an unsuccessful answer or no output amount). 429/5xx are retried (BADexExchange._get)."""
        r = self._get(api_base + BARouteConstants.External.BARaydium.SWAP_BASE_IN, dict(inputMint=mint_in, outputMint=mint_out, amount=amount_in, slippageBps=0, txVersion=BAVocabularyConstants.TX_VERSION))
        if r is None: return None
        body = r.json()
        d = body.get(BAFieldConstants.DATA) if body.get(BAFieldConstants.SUCCESS) else None
        if not d or not d.get(BAFieldConstants.OUTPUT_AMOUNT) or int(d[BAFieldConstants.OUTPUT_AMOUNT]) <= 0: return None
        impact = d.get(BAFieldConstants.PRICE_IMPACT_PCT)                                              # a percentage (0.02 = 0.02 % = 2 bps)
        hops = len(d.get(BAFieldConstants.ROUTE_PLAN) or [])
        return BASwapQuote(amount_in=int(d[BAFieldConstants.INPUT_AMOUNT]), amount_out=int(d[BAFieldConstants.OUTPUT_AMOUNT]), price_impact_bps=float(impact) * 100 if impact is not None else None,
                         router=BAVocabularyConstants.RAYDIUM, swap_type=f"{hops}{BAPatternConstants.HOP}{BAFieldConstants.S if hops != 1 else BAPatternConstants.EMPTY}", ts=int(time.time() * 1000))

    def token_prices(self, addresses):
        d = get_json(DATA_BASE + BARouteConstants.External.BARaydium.MINT_PRICE, mints=BAPatternConstants.COMMA.join(addresses))
        if not d.get(BAFieldConstants.SUCCESS): raise BAUpstreamError(BAErrorsConstants.errors.raydium.priceRefused)
        return {a: float(v) for a, v in (d.get(BAFieldConstants.DATA) or {}).items() if v}

    def describe_token(self, api_base, address, chain=None):
        d = get_json(DATA_BASE + BARouteConstants.External.BARaydium.MINT_IDS, mints=address)
        tok = next((t for t in (d.get(BAFieldConstants.DATA) or []) if t and t.get(BAFieldConstants.ADDRESS) == address), None)
        if not tok: raise BABadRequestError(BAErrorsConstants.errors.raydium.unknownToken)
        return tok[BAFieldConstants.SYMBOL], int(tok[BAFieldConstants.DECIMALS])
