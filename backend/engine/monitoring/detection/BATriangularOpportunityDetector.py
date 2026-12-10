"""Triangles on one exchange, for the three markets a user explicitly picked. No fetching of its own: the collector's
scheduler and the shared BAEvaluationBoard keep those markets current, and this tracker only reads the board after every cycle.
Rising edges call `listeners` (fn(watch, hit)): the hook for alerts and a future trading layer. No orders."""
import threading

from ....repository import BAQuotesRepository as quotes
from ....repository import BASettingsRepository as settings
from ...opportunity.BAOpportunityLoader import load
from ...memory import memory
from ..evaluation import market_assets, market_leg, market_names
from ..evaluation.BAEvaluationTriangleFinder import find_triangles, scan
from .BAOpportunityDetector import BAOpportunityDetector
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


def markets_for(w):
    """The three markets of a triangular opportunity (dicts from quotes.get_market)."""
    return [m for m in (quotes.get_market(i) for i in w.market_ids) if m]


class BATriangularOpportunityDetector(BAOpportunityDetector):
    def __init__(self):
        self.listeners = []                                  # fn(watch, hit): once per rising edge
        self.results, self._seen = {}, {}                    # opportunity id -> scan result; (id, triangle key) -> first seen ms
        self._lock = threading.Lock()

    def run(self, now_ms):
        """One evaluation of every enabled triangular opportunity (the collector calls it after each cycle)."""
        ws = load(enabled_only=True, type=BAVocabularyConstants.TRIANGULAR)
        with self._lock:
            ids = {w.id for w in ws}
            for wid in set(self.results) - ids: del self.results[wid]
            for k in [k for k in self._seen if k[0] not in ids]: del self._seen[k]
        for w in ws:
            try: res = self._scan(w, now_ms)
            except Exception as e: res = dict(error=f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}", ts=now_ms)
            with self._lock: self.results[w.id] = res

    def _scan(self, w, now_ms):
        ms = markets_for(w); labels = {m[BAFieldConstants.ID]: market_leg(m) for m in ms}       # shown: symbols (a DEX pair is named by addresses)
        names = {k: v for m in ms for k, v in market_names(m).items()}                          # asset key -> symbol, so a path stays readable
        start = market_assets(ms[0])[1] if ms else None                          # the quote asset of market 1, as the board keys it
        edges = [e for m in ms for e in memory.board.get(m[BAFieldConstants.EXCHANGE], m[BAFieldConstants.ID])]
        res = scan(find_triangles(edges, start, settings.value(BASettingKeyConstants.TRI_MAX_TRIANGLES)), now_ms, w.min_net_bps, settings.value(BASettingKeyConstants.TRI_MAX_ROWS), labels, names)
        res.update(ts=now_ms, error=None, markets=len(ms))
        self._track(w, res, now_ms)
        return res

    def _track(self, w, res, now_ms):
        """`lasted_s` of every listed hit; listeners for the hits that are new (rising edge only)."""
        keys = res.pop(BAFieldConstants.HIT_KEYS)
        for k in [k for k in self._seen if k[0] == w.id and k[1] not in keys]: del self._seen[k]
        for h in res[BAFieldConstants.HITS]:
            first = self._seen.get((w.id, h[BAFieldConstants.KEY]))
            if first is None:
                self._seen[(w.id, h[BAFieldConstants.KEY])] = now_ms; h[BAFieldConstants.LASTED_S] = 0
                for fn in list(self.listeners):
                    try: fn(w, h)
                    except Exception: pass                    # a broken listener never stops the cycle
            else: h[BAFieldConstants.LASTED_S] = round((now_ms - first) / 1000)
        for k in keys: self._seen.setdefault((w.id, k), now_ms)

    def result(self, wid):
        with self._lock: return self.results.get(wid)

    def hits(self, opportunity, now_ms):
        """The hits of the scan this cycle already computed for `opportunity` (already filtered by its level)."""
        res = self.result(opportunity.id) or {}
        return [dict(label=h.get(BAFieldConstants.PATH) or str(h.get(BAFieldConstants.KEY)), net_bps=h[BAFieldConstants.NET_BPS], size=h.get(BAFieldConstants.SIZE),
                     size_asset=h.get(BAFieldConstants.START_LABEL) or h.get(BAFieldConstants.START), legs=h.get(BAFieldConstants.LEGS) or [], fees_bps=[]) for h in res.get(BAFieldConstants.HITS) or []]


triangular = BATriangularOpportunityDetector()
