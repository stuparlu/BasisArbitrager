"""The live order books of the markets somebody is looking at, and the demand for them. One book per market at the deepest depth anybody
asked for, kept as fetched (full ladder: [[price, size], ...], best first, no rounding, no summary); a shallower reader gets the first N
rows. The demand says which markets to fetch and until when; BAMonitoringScheduler turns it into book items under the same request budget
as every other fetch (docs/memory-plan.md 3.2)."""
import threading

from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals
from .BAMemoryPart import BAMemoryPart


class BABookMemory(BAMemoryPart):
    def __init__(self): self._books, self._want, self._lock = {}, {}, threading.Lock()

    # ---- the stored books
    def put(self, market_id, book):
        """Store a fetched book: {bids: [[price, size], ...], asks: [...], ts?}; the ladder stays as fetched, no rounding."""
        with self._lock: self._books[market_id] = dict(book)

    def get(self, market_id, depth=None):
        """The stored book, its ladders cut to `depth` levels when fewer are asked for than were fetched; None when there is none."""
        with self._lock: book = self._books.get(market_id)
        if not book: return None
        if not depth: return dict(book)
        return dict(book, **{BAFieldConstants.BIDS: book[BAFieldConstants.BIDS][:depth], BAFieldConstants.ASKS: book[BAFieldConstants.ASKS][:depth]})

    def ts(self, market_id):
        """When the stored book was fetched (unix ms), or None."""
        with self._lock: return (self._books.get(market_id) or {}).get(BAFieldConstants.TS)

    def drop(self, market_id):
        with self._lock: self._books.pop(market_id, None)

    # ---- the demand: who wants which market at which depth, until when
    def want(self, market_id, depth, until_ms):
        """Register a viewer: the market is fetched at the deepest depth asked for while any viewer still wants it."""
        with self._lock:
            d, u = self._want.get(market_id, (0, 0))
            self._want[market_id] = (max(int(depth), d), max(int(until_ms), u))

    def wanted(self, now_ms):
        """{market_id: depth} of the viewers that have not expired yet (expired entries are dropped here)."""
        with self._lock:
            for mid in [mid for mid, (_, until) in self._want.items() if until <= now_ms]: del self._want[mid]
            return {mid: d for mid, (d, _) in self._want.items()}

    def keep(self, market_ids):
        """Forget the books of markets that are no longer watched (the demand is left alone: it expires by itself)."""
        with self._lock:
            for mid in set(self._books) - set(market_ids): del self._books[mid]

    def clear(self):
        with self._lock: self._books.clear(); self._want.clear()

    def status(self, now_ms=0, interval_ms=None):
        """Counts for the collector state: stored books, viewers, and viewers whose book is missing or older than 3 cycles."""
        with self._lock:
            books, want = dict(self._books), dict(self._want)
        stale = 0
        if interval_ms:
            limit = interval_ms * BAEngineLiterals.BOOK_STALE_CYCLES
            stale = sum(1 for mid in want if (books.get(mid) or {}).get(BAFieldConstants.TS) is None or now_ms - books[mid][BAFieldConstants.TS] > limit)
        return dict(books=len(books), books_watched=len(want), books_stale=stale)
