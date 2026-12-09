"""The BAQuoteBoard: the latest edges of every watched market, in memory. Whoever has a fresh quote puts its edges here (today the scheduler, for
streamed and fetched markets alike; a bulk source per exchange later); readers (the triangular and DEX-cycle detectors) take a consistent copy.
It never writes anywhere and forgets a market when it is no longer watched."""
import threading

from .BAEdge import BAEdge
from ...common.constants.BAFieldConstants import BAFieldConstants


class BAQuoteBoard:
    def __init__(self):
        self._lock = threading.Lock()
        self._edges: dict[tuple[str, object], tuple[BAEdge, ...]] = {}          # (venue, key) -> edges; key = market id

    def put(self, venue, key, edges):
        """Replace everything the board holds for (venue, key); None entries are dropped, nothing left = the key is forgotten."""
        edges = tuple(e for e in edges if e is not None)
        with self._lock:
            if edges: self._edges[(venue, key)] = edges
            else: self._edges.pop((venue, key), None)

    def drop(self, venue, key=None):
        """Forget one key of a venue, or the whole venue."""
        with self._lock:
            for k in [k for k in self._edges if k[0] == venue and (key is None or k[1] == key)]: del self._edges[k]

    def prune(self, keep):
        """Forget every market whose id is not in `keep` (the watched ones)."""
        keep = set(keep)
        with self._lock:
            for k in [k for k in self._edges if k[1] not in keep]: del self._edges[k]

    def edges(self, venue=None, from_asset=None, to_asset=None):
        """A copy of the edges, optionally of one venue and/or starting / ending at one asset."""
        with self._lock: rows = [e for es in self._edges.values() for e in es]
        return [e for e in rows if (venue is None or e.venue == venue) and (from_asset is None or e.from_asset == from_asset) and (to_asset is None or e.to_asset == to_asset)]

    def get(self, venue, key): 
        with self._lock: return list(self._edges.get((venue, key), ()))

    def status(self):
        """{venue: {markets, edges, oldest_ts}} for the state page."""
        with self._lock: items = list(self._edges.items())
        out = {}
        for (venue, _), es in items:
            s = out.setdefault(venue, dict(markets=0, edges=0, oldest_ts=None)); s[BAFieldConstants.MARKETS] += 1; s[BAFieldConstants.EDGES] += len(es)
            ts = [e.ts for e in es if e.ts is not None]
            if ts and (s[BAFieldConstants.OLDEST_TS] is None or min(ts) < s[BAFieldConstants.OLDEST_TS]): s[BAFieldConstants.OLDEST_TS] = min(ts)
        return out


board = BAQuoteBoard()
