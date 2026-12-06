from abc import ABC, abstractmethod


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
        """Live depth: {kind: 'orderbook', bids, asks} or {kind: 'quotes', levels}. Never stored."""

    @abstractmethod
    def validate(self, ex, market_type, symbol, quote) -> None:
        """Raise ValueError when the venue has no such market. `ex` is the exchange entity."""

    def check_account(self, credentials, is_demo) -> tuple[bool, str]:
        """Read-only connection check with an account's stored credentials."""
        return False, f"no connection test for '{self.name}' yet"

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
