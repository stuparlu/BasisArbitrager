"""The ONE owner of every in-memory thing the engine holds: the cycle's opportunities, the quote edges, the live books and the
per-market records. The rest of the backend imports `memory` and calls these methods only — a part is never imported from outside this
package (docs/memory-plan.md). No part issues SQL and no part calls an adapter: venue calls stay in BAMonitoringScheduler, under
BAMonitoringRestRateLimiter."""
from .BABookMemory import BABookMemory
from .BAMarketMemory import BAMarketMemory
from .BAOpportunityMemory import BAOpportunityMemory
from .BAQuoteMemory import BAQuoteMemory


class BAMemoryStore:
    """The façade. Parts underneath, one import point above."""

    def __init__(self):
        self._opportunities, self._quotes, self._books, self._markets = BAOpportunityMemory(), BAQuoteMemory(), BABookMemory(), BAMarketMemory()

    # ---- the watched markets and their records
    def sync_markets(self, watched, keep=()): self._markets.sync(watched, keep)
    def quote_ok(self, market_id, ts_ms): self._markets.ok(market_id, ts_ms)
    def book_ok(self, market_id, ts_ms): self._markets.book_ok(market_id, ts_ms)
    def fail(self, market_id, message): self._markets.fail(market_id, message)
    def last_quote_ms(self, market_id): return self._markets.last(market_id)
    def market(self, market_id): return self._markets.get(market_id)
    def errors(self): return self._markets.errors()

    # ---- the cycle's opportunities
    def set_opportunities(self, items): self._opportunities.set(items)
    def opportunities(self): return self._opportunities.items()

    # ---- the quote edges (one board, one instance)
    @property
    def board(self): return self._quotes.board
    def put_edges(self, venue, market_id, edges): self.board.put(venue, market_id, edges)

    # ---- the live books
    def want_book(self, market_id, depth, until_ms): self._books.want(market_id, depth, until_ms)
    def wanted_books(self, now_ms): return self._books.wanted(now_ms)
    def put_book(self, market_id, book): self._books.put(market_id, book)
    def book(self, market_id, depth=None): return self._books.get(market_id, depth)
    def book_ts(self, market_id): return self._books.ts(market_id)
    def drop_book(self, market_id): self._books.drop(market_id)
    def keep_books(self, market_ids): self._books.keep(market_ids)

    # ---- the whole store
    def clear(self):
        for part in (self._opportunities, self._quotes, self._books, self._markets): part.clear()

    def status(self, now_ms=0, interval_ms=None):
        return dict(**self._markets.status(), **self._opportunities.status(), **self._quotes.status(), **self._books.status(now_ms, interval_ms))


memory = BAMemoryStore()
