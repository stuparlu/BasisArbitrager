import time

from ...common.dex.BADexExchange import BADexExchange
from ...common.BARestEngine import BARestEngine
from ...common.dex.BADexExchangeSwapQuote import BADexExchangeSwapQuote
from .....common.constants.BAErrorsConstants import BAErrorsConstants

from .....common.dependencies.errors import BABadRequestError
from .....common.constants.BARouteConstants import BARouteConstants
from .....common.constants.BASettingKeyConstants import BASettingKeyConstants
from .....common.constants.BAFieldConstants import BAFieldConstants
from .....common.constants.BAHttpConstants import BAHttpConstants
from .....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BAJupiter(BADexExchange):
    """BAJupiter (Solana DEX): the `swap_quote` capability on ONE endpoint, `{api_base}/swap/v2/order` (keyless; no `taker` = a quote only, nothing is signed
    or sent). Its reply carries the USD value of both sides, which BADexExchange uses to size quotes. `/tokens/v2/search` is called only when a token is
    added on Admin > Tokens (`describe_token`). Sizes and limits: settings `dex.jupiter.*`; request budget: `sched.jupiter.*`."""
    name = BAVocabularyConstants.JUPITER
    chains = {BAVocabularyConstants.CHAIN_SOLANA: BAVocabularyConstants.CHAIN_SOLANA}

    def quote_swap(self, api_base, mint_in, mint_out, amount_in, chain=None) -> BADexExchangeSwapQuote | None:
        """None = no route (HTTP 4xx other than 429, or no output amount: retrying will not help). 429/5xx are retried (BADexExchange._get); on 429 the wait is
        read from the `x-ratelimit-reset` header (epoch seconds) when present, else the step backoff, and never longer than http.timeout_s."""
        r = self._get(api_base + BARouteConstants.External.Jupiter.ORDER, dict(inputMint=mint_in, outputMint=mint_out, amount=amount_in))
        if r is None: return None
        d = r.json()
        if not d.get(BAFieldConstants.OUT_AMOUNT) or int(d[BAFieldConstants.OUT_AMOUNT]) <= 0: return None
        return BADexExchangeSwapQuote(
            amount_in=int(d[BAFieldConstants.IN_AMOUNT]), amount_out=int(d[BAFieldConstants.OUT_AMOUNT]), in_usd=d.get(BAFieldConstants.IN_USD_VALUE), out_usd=d.get(BAFieldConstants.OUT_USD_VALUE),
            price_impact_bps=float(d[BAFieldConstants.PRICE_IMPACT_PCT]) * 1e4 if d.get(BAFieldConstants.PRICE_IMPACT_PCT) is not None else None, fee_bps=d.get(BAFieldConstants.FEE_BPS),
            router=d.get(BAFieldConstants.ROUTER), swap_type=d.get(BAFieldConstants.SWAP_TYPE), gasless=d.get(BAVocabularyConstants.FLAG_GASLESS), request_id=d.get(BAFieldConstants.REQUEST_ID), ts=int(time.time() * 1000))

    def _wait(self, r, i, cap):
        step = self.setting(BASettingKeyConstants.DEX_RETRY_BACKOFF_S) * (i + 1)
        if r.status_code == 429:
            try: step = float(r.headers[BAHttpConstants.HEADER_RATE_LIMIT_RESET]) - time.time()
            except (KeyError, ValueError): pass
        return max(0.0, min(step, cap))

    def describe_token(self, api_base, address, chain=None):
        toks = {t[BAFieldConstants.ID]: t for t in BARestEngine.get_json(api_base + BARouteConstants.External.Jupiter.TOKEN_SEARCH, query=address)}
        if address not in toks: raise BABadRequestError(BAErrorsConstants.errors.jupiter.unknownToken)
        return toks[address][BAFieldConstants.SYMBOL], int(toks[address][BAFieldConstants.DECIMALS])
