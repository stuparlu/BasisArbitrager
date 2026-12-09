"""The base class every venue adapter subclasses: one public fetch, batching, live order books, validation, an account check and
the optional websocket-feed contract. Venue limits are never here: they are the feed.<name>.* settings, so nobody edits code when
an exchange changes one."""
from abc import ABC, abstractmethod

from ....common.constants.BAAccountCheckConstants import BAAccountCheckConstants
from ....common.constants.BAErrorsConstants import BAErrorsConstants
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.dependencies.errors import BABadRequestError


class BAExchange(ABC):
    """One venue. Subclass, set `name` (= exchanges.name in the database) and register it in engine/exchanges/__init__.py.
    Public endpoints only; no keys are needed except for `check_account`."""
    name: str

    @abstractmethod
    def fetch(self, m) -> dict:
        """Best quote of market dict `m` (from repository.quotes): {bid, ask, price, bid_depth?, ask_depth?}."""

    def max_age_s(self, m) -> int:
        """Seconds a quote of market `m` stays usable (0 = no limit); a venue may have its own, the default is the global collector.max_quote_age_s."""
        from ....repository import BASettingsRepository as settings
        return settings.value(BASettingKeyConstants.COLLECTOR_MAX_QUOTE_AGE_S)

    def gas_bps(self, m) -> float:
        """Network fee of one swap on market `m`, in bps of its quote size (only a DEX has one)."""
        return 0.0

    @property
    def capabilities(self):
        """What this venue can do for the engine (shown on Admin > Exchanges): bulk_book = one request prices many markets, stream = websocket quotes
        (a DEX adapter adds swap_quote)."""
        return [c for c, on in ((BAFieldConstants.BULK_BOOK, self.batch), (BAFieldConstants.STREAM, self.streamable)) if on]

    calls_per_fetch = 1  # HTTP requests one `fetch` makes (what the scheduler charges against sched.<exchange>.rps)
    batch = False        # True when fetch_many answers a whole group of markets with fewer requests than one per market

    def fetch_many(self, markets) -> dict:
        """{market id: quote dict | Exception} for several markets of this venue. Default: one `fetch` each; override together with `batch = True`
        when the venue has an all-markets endpoint (one request fills every market of the group)."""
        out = {}
        for m in markets:
            try: out[m[BAFieldConstants.ID]] = self.fetch(m)
            except Exception as e: out[m[BAFieldConstants.ID]] = e
        return out

    @abstractmethod
    def book(self, m, depth) -> dict:
        """Live depth: {kind: 'orderbook', bids, asks}. Never stored. (A DEX never gets here: service/books.py serves its latest stored quote.)"""

    @abstractmethod
    def validate(self, ex, market_type, symbol, quote, tokens=None) -> None:
        """Raise ValueError when the venue has no such market. `ex` is the exchange entity. A CEX market is named by `symbol`; a DEX market by
        `tokens` = (base token, quote token) rows and has no symbol."""

    def describe_token(self, api_base, address, chain=None) -> tuple[str, int]:
        """(symbol, decimals) of the token at `address`; ValueError when it is not a real token. Only DEX adapters implement it (Admin > Tokens)."""
        raise BABadRequestError(BAErrorsConstants.errors.exchange.cannotLookUpTokens, name=self.name)

    def check_account(self, credentials, is_demo) -> tuple[bool, str]:
        """Read-only connection check with an account's stored credentials."""
        return False, BAAccountCheckConstants.accountCheck.noTest.fill(name=self.name)

    # ---- websocket feed (optional). An adapter that can stream sets `streamable = True` and implements the five methods below; the
    # limits (streams per connection, batch size, pauses, ping) are NOT here, they are the settings feed.<name>.* so nobody edits code when a venue changes them.
    streamable = False

    def stream_group(self, m) -> str | None:
        """Connection key of market `m` (Bybit: its category; one connection per key), or None when this market cannot stream."""
        return None

    def stream_url(self, group) -> str:
        raise NotImplementedError

    def stream_topic(self, m) -> str:
        """The topic string `stream_parse` reports for market `m`."""
        raise NotImplementedError

    def stream_subscribe(self, topics, subscribe=True) -> list[str]:
        """Text messages (already batched by the feed.<name>.subscribe_batch setting) that subscribe (or unsubscribe) the topics."""
        raise NotImplementedError

    def stream_ping(self) -> str | None:
        """Application-level ping message, or None when websocket ping frames are used."""
        return None

    def book_stream(self, m) -> BAFieldConstants.BOOK_STREAM_NONE:
        """A new live order book stream for market `m` (shown on Live market while somebody watches it), or None when this market has none (REST then)."""
        return None

    def stream_parse(self, raw) -> list[tuple[str, dict]]:
        """One received text message -> [(topic, quote)] with quote = {bid, ask, price, bid_depth, ask_depth}; acks, pongs and junk -> []."""
        return []
