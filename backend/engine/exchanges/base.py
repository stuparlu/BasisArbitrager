from abc import ABC, abstractmethod


class Exchange(ABC):
    """One venue. Subclass, set `name` (= exchanges.name in the database) and register it in engine/exchanges/__init__.py.
    Public endpoints only; no keys are needed except for `check_account`."""
    name: str

    @abstractmethod
    def fetch(self, m) -> dict:
        """Best quote of market dict `m` (from repository.quotes): {bid, ask, price, bid_depth?, ask_depth?}."""

    @abstractmethod
    def book(self, m, depth) -> dict:
        """Live depth: {kind: 'orderbook', bids, asks} or {kind: 'quotes', levels}. Never stored."""

    @abstractmethod
    def validate(self, ex, market_type, symbol, quote) -> None:
        """Raise ValueError when the venue has no such market. `ex` is the exchange entity."""

    def check_account(self, credentials, is_demo) -> tuple[bool, str]:
        """Read-only connection check with an account's stored credentials."""
        return False, f"no connection test for '{self.name}' yet"
