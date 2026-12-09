import time
from abc import abstractmethod

from .....repository import BASettingsRepository as settings
from ..BAExchange import BAExchange
from ..BARestEngine import BARestEngine
from .BADexExchangeSwapQuote import BADexExchangeSwapQuote
from .....common.constants.BAErrorsConstants import BAErrorsConstants

from .....common.dependencies.errors import BABadRequestError, BAUpstreamError
from .....common.constants.BASettingKeyConstants import BASettingKeyConstants
from .....common.constants.BAFieldConstants import BAFieldConstants
from .....common.constants.BAPatternConstants import BAPatternConstants
from .....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BADexExchange(BAExchange):
    """A DEX venue: anything that can quote a swap between two tokens (an aggregator API, or a router/quoter contract behind an RPC node).
    A subclass supplies the `swap_quote` capability, `quote_swap` and `describe_token`; this class turns it into the interface the collector and the
    pair forms use (`fetch` = bid/ask from two sized swap quotes, `validate`). Its limits and sizes are the settings `dex.<name>.*` (one `_dex(...)` line
    per adapter in entity/setting.py). A token is `(address, decimals)`; prices are learned from the quotes' own USD values (see `_ensure_prices`)."""
    calls_per_fetch = 2              # a sell quote + a buy quote
    chains = ()                      # chains this venue can quote, as {our chain slug: the venue's id}; empty = not checked
    quote_has_usd = True             # False: the venue's quotes carry no USD values, the adapter implements `token_prices` (and gets dex.<name>.price_max_age_s)

    def __init__(self):
        self._usd = {}               # token address -> USD per whole token, from the latest quote that valued it (or from `token_prices`)
        self._usd_at = {}            # token address -> when that price was taken (time.time())

    @property
    def capabilities(self):
        return [BAFieldConstants.SWAP_QUOTE] + super().capabilities

    def setting(self, key):
        return settings.value(key.format(exchange=self.name))

    def max_age_s(self, m):
        """`dex.<name>.max_quote_age_s` when set (> 0), else the global limit."""
        return self.setting(BASettingKeyConstants.DEX_MAX_QUOTE_AGE_S) or super().max_age_s(m)

    def gas_bps(self, m):
        """`dex.<name>.gas_usd` as bps of the quote size `dex.<name>.quote_usd`: folded into the cost of every route with a swap on this DEX."""
        size = self.setting(BASettingKeyConstants.DEX_QUOTE_USD)
        return self.setting(BASettingKeyConstants.DEX_GAS_USD) / size * 1e4 if size else 0.0

    # ---- what a concrete DEX adapter implements
    @abstractmethod
    def quote_swap(self, api_base, token_in, token_out, amount_in, chain=None) -> BADexExchangeSwapQuote | None:
        """Quote `amount_in` (base units) of token address `token_in` into `token_out` on `chain` (the exchange's chain; a venue that serves one chain ignores
        it); None = no route. Never signs or sends anything."""

    def valid_address(self, address) -> bool:
        """Whether `address` has the right shape for a token of this venue's chains (checked before any request)."""
        return True

    def normalize_address(self, address) -> str:
        """The one spelling in which a token address is stored and compared (an EVM address is case-insensitive: lower case)."""
        return address

    @abstractmethod
    def describe_token(self, api_base, address, chain=None) -> tuple[str, int]:
        """(symbol, decimals) of the token at `address` on `chain` (the chain of the exchange row); ValueError when it is not a real token."""

    def token_prices(self, addresses) -> dict:
        """{address: USD per whole token} for venues whose quotes carry no USD values (`quote_has_usd = False`); only those implement it."""
        raise NotImplementedError

    def _get(self, url, params):
        """GET with the venue's retry rules: the response on HTTP 200; None for a 4xx other than 429 (retrying cannot help, = no route) and when every attempt
        met a 429 or 5xx. Attempts and backoff are the settings dex.<name>.max_attempts / retry_backoff_s; the wait is capped at http.timeout_s;
        `_wait` may read the venue's own rate-limit hint."""
        cap = settings.value(BASettingKeyConstants.HTTP_TIMEOUT_S)
        for i in range(self.setting(BASettingKeyConstants.DEX_MAX_ATTEMPTS)):
            r = BARestEngine.request(url, params=params, timeout=cap)
            if r.status_code == 200: return r
            if r.status_code != 429 and r.status_code < 500: return None
            time.sleep(self._wait(r, i, cap))
        return None

    def _wait(self, r, i, cap):
        return max(0.0, min(self.setting(BASettingKeyConstants.DEX_RETRY_BACKOFF_S) * (i + 1), cap))

    # ---- tokens and prices (a token here is (address, decimals))
    def _learn(self, q, tin, tout):
        """Keep the USD price of both tokens of a quote (its own valuation), so the next quote can be sized in USD without any stable-coin assumption."""
        for (addr, dec), amount, usd in ((tin, q.amount_in, q.in_usd), (tout, q.amount_out, q.out_usd)):
            if usd and amount: self._usd[addr] = usd / (amount / 10 ** dec); self._usd_at[addr] = time.time()

    def _ensure_prices(self, api_base, b, q, chain=None):
        """Make sure both tokens have a USD price. Quotes with USD values (`quote_has_usd`): with no price known, ONE probe quote of 0.01 base token (only its
        USD values are read) gives both. Otherwise the adapter's `token_prices` is asked, again when the prices are older than dex.<name>.price_max_age_s."""
        if self.quote_has_usd:
            if b[0] in self._usd and q[0] in self._usd: return
            pq = self.quote_swap(api_base, b[0], q[0], 10 ** max(b[1] - 2, 0), chain)
            if pq is None: raise BAUpstreamError(BAErrorsConstants.errors.dex.noSwapRoute)
            self._learn(pq, b, q)
            if b[0] not in self._usd or q[0] not in self._usd: raise BAUpstreamError(BAErrorsConstants.errors.dex.noUsdValue, name=self.name)
            return
        now = time.time(); limit = self.setting(BASettingKeyConstants.DEX_PRICE_MAX_AGE_S)
        if all(a in self._usd and now - self._usd_at.get(a, 0) <= limit for a in (b[0], q[0])): return
        prices = self.token_prices([b[0], q[0]])
        for a in (b[0], q[0]):
            if not prices.get(a): raise BAUpstreamError(BAErrorsConstants.errors.dex.noUsdPrice, name=self.name, token=a)
            self._usd[a] = float(prices[a]); self._usd_at[a] = now

    def _market(self, m):
        if not m.get(BAFieldConstants.BASE_ADDRESS) or not m.get(BAFieldConstants.QUOTE_ADDRESS): raise BABadRequestError(BAErrorsConstants.errors.dex.marketNoTokens)
        b, q = (m[BAFieldConstants.BASE_ADDRESS], m[BAFieldConstants.BASE_DECIMALS]), (m[BAFieldConstants.QUOTE_ADDRESS], m[BAFieldConstants.QUOTE_DECIMALS])
        self._ensure_prices(m[BAFieldConstants.API_BASE], b, q, m.get(BAFieldConstants.CHAIN))
        return m[BAFieldConstants.API_BASE], b, q, m.get(BAFieldConstants.CHAIN)

    def _sized(self, base, b, q, usd, chain=None):
        """(sell quote base -> quote, buy quote quote -> base) of `usd` dollars each; prices are refreshed from the replies."""
        qs = self.quote_swap(base, b[0], q[0], round(usd / self._usd[b[0]] * 10 ** b[1]), chain)
        qb = self.quote_swap(base, q[0], b[0], round(usd / self._usd[q[0]] * 10 ** q[1]), chain)
        if qs: self._learn(qs, b, q)
        if qb: self._learn(qb, q, b)
        return qs, qb

    # ---- BAExchange interface
    def fetch(self, m):
        base, b, q, chain = self._market(m)
        qs, qb = self._sized(base, b, q, self.setting(BASettingKeyConstants.DEX_QUOTE_USD), chain)              # a DEX has no order book: bid/ask come from swap quotes of this size
        if not qs or not qb: raise BAUpstreamError(BAErrorsConstants.errors.dex.noSwapRoute)
        bid = (qs.amount_out / 10 ** q[1]) / (qs.amount_in / 10 ** b[1])       # sell base -> quote
        ask = (qb.amount_in / 10 ** q[1]) / (qb.amount_out / 10 ** b[1])       # buy base with quote
        routes = list(dict.fromkeys(f"{x.router}{BAPatternConstants.SPACE}{x.swap_type}".strip() for x in (qs, qb) if x.router or x.swap_type))
        impacts = [abs(x.price_impact_bps) for x in (qs, qb) if x.price_impact_bps is not None]
        return dict(bid=bid, ask=ask, price=(bid + ask) / 2,                    # no depth: a DEX has no book
                    route=BAPatternConstants.SPACED_SLASH.join(routes) or None, impact_bps=round(max(impacts), 2) if impacts else None)      # what the quotes say about themselves (informational: already inside bid/ask)

    def book(self, m, depth):
        """A DEX has no order book, and the live view reads the latest stored quote (service/books.py) instead of calling the venue."""
        raise BABadRequestError(BAErrorsConstants.errors.dex.noOrderBook, name=self.name)

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type != BAVocabularyConstants.DEX: raise BABadRequestError(BAErrorsConstants.errors.dex.dexMarketsOnly, name=self.name)
        if not tokens: raise BABadRequestError(BAErrorsConstants.errors.dex.needsTokens, name=self.name)
        b, q = [(t.address, t.decimals) for t in tokens]
        try: self._ensure_prices(ex.api_base, b, q, getattr(ex, BAFieldConstants.CHAIN, None))
        except RuntimeError as e: raise BABadRequestError(BAErrorsConstants.errors.dex.cannotQuote, name=self.name, reason=e)
        usd = self.setting(BASettingKeyConstants.DEX_VALIDATE_USD)
        if not self.quote_swap(ex.api_base, q[0], b[0], round(usd / self._usd[q[0]] * 10 ** q[1]), getattr(ex, BAFieldConstants.CHAIN, None)):          # a token without a swap route is useless
            raise BABadRequestError(BAErrorsConstants.errors.dex.noRouteAtSize, name=self.name)
