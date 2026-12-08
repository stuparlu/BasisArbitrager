from abc import ABC, abstractmethod
from ....strings import T
from ....util.errors import BadRequest


class BookGap(Exception):
    """A streamed order book lost a message: the connection is reopened (its first message is a full snapshot again)."""


class BookStream:
    """One market's live order book over a websocket: pure protocol and book keeping, no I/O (the feed supervisor owns the socket), so tests feed recorded messages.
    A fresh instance per connection: it starts empty and `top` stays None until the venue has sent a full book."""
    depth = 0                       # most levels it can serve; a deeper request is answered over REST
    url = ""

    def subscribe(self) -> list[str]:
        """Messages to send after connecting (none when the url already names the stream)."""
        return []

    def ping(self) -> str | None:
        """Application-level ping message, or None when websocket ping frames are used."""
        return None

    def feed(self, raw) -> bool:
        """Apply one received text message; True when the book changed; raise BookGap when the sequence broke. Acks, pongs and junk -> False."""
        return False

    def top(self, n):
        """([[price, size], ...] bids best first, asks best first) with at most n levels, or None before the first full book."""
        return None


class Exchange(ABC):
    """One venue. Subclass, set `name` (= exchanges.name in the database) and register it in engine/exchanges/__init__.py.
    Public endpoints only; no keys are needed except for `check_account`."""
    name: str

    @abstractmethod
    def fetch(self, m) -> dict:
        """Best quote of market dict `m` (from repository.quotes): {bid, ask, price, bid_depth?, ask_depth?}."""

    def max_age_s(self, m) -> int:
        """Seconds a quote of market `m` stays usable (0 = no limit); a venue may have its own, the default is the global collector.max_quote_age_s."""
        from ....repository import settings
        return settings.value("collector.max_quote_age_s")

    def gas_bps(self, m) -> float:
        """Network fee of one swap on market `m`, in bps of its quote size (only a DEX has one)."""
        return 0.0

    @property
    def capabilities(self):
        """What this venue can do for the engine (shown on Admin > Exchanges): bulk_book = one request prices many markets, stream = websocket quotes
        (a DEX adapter adds swap_quote)."""
        return [c for c, on in (("bulk_book", self.batch), ("stream", self.streamable)) if on]

    calls_per_fetch = 1  # HTTP requests one `fetch` makes (what the scheduler charges against sched.<exchange>.rps)
    batch = False        # True when fetch_many answers a whole group of markets with fewer requests than one per market

    def fetch_many(self, markets) -> dict:
        """{market id: quote dict | Exception} for several markets of this venue. Default: one `fetch` each; override together with `batch = True`
        when the venue has an all-markets endpoint (one request fills every market of the group)."""
        out = {}
        for m in markets:
            try: out[m["id"]] = self.fetch(m)
            except Exception as e: out[m["id"]] = e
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
        raise BadRequest(T.errors.exchange.cannotLookUpTokens, name=self.name)

    def check_account(self, credentials, is_demo) -> tuple[bool, str]:
        """Read-only connection check with an account's stored credentials."""
        return False, T.accountCheck.noTest.fill(name=self.name)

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

    def book_stream(self, m) -> "BookStream | None":
        """A new live order book stream for market `m` (shown on Live market while somebody watches it), or None when this market has none (REST then)."""
        return None

    def stream_parse(self, raw) -> list[tuple[str, dict]]:
        """One received text message -> [(topic, quote)] with quote = {bid, ask, price, bid_depth, ask_depth}; acks, pongs and junk -> []."""
        return []
