"""One market's live order book over a websocket: pure protocol and book keeping, no I/O (the feed supervisor owns the socket),
so tests feed recorded messages. A fresh instance per connection: it starts empty and `top` stays None until the venue has sent
a full book."""
from ....common.constants.BAPatternConstants import BAPatternConstants


class BABookStream:
    depth = 0                       # most levels it can serve; a deeper request is answered over REST
    url = BAPatternConstants.EMPTY

    def subscribe(self) -> list[str]:
        """Messages to send after connecting (none when the url already names the stream)."""
        return []

    def ping(self) -> str | None:
        """Application-level ping message, or None when websocket ping frames are used."""
        return None

    def feed(self, raw) -> bool:
        """Apply one received text message; True when the book changed; raise BABookGap when the sequence broke. Acks, pongs and junk -> False."""
        return False

    def top(self, n):
        """([[price, size], ...] bids best first, asks best first) with at most n levels, or None before the first full book."""
        return None
