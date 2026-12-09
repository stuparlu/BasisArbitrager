import json


from ..common.BABookGap import BABookGap
from ..common.BABookStream import BABookStream

from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BABybitBook(BABookStream):
    """`orderbook.50.<SYMBOL>`: a snapshot, then deltas (size 0 removes a level). `u` counts the pushes: a gap breaks the book, `u == 1` is a snapshot after a venue restart."""
    depth = 50

    def __init__(self, category, symbol):
        self.topic, self.url = f"{BAVocabularyConstants.STREAM_ORDERBOOK_FIFTY}{symbol}", f"{BAPatternConstants.WSS_STREAM_BYBIT_COM_V5_PUBLIC}{category}"
        self.bids, self.asks, self.u, self.ready = {}, {}, None, False

    def subscribe(self): return [json.dumps({BAFieldConstants.OP: BAVocabularyConstants.WS_OP_SUBSCRIBE, BAFieldConstants.ARGS: [self.topic]})]

    def ping(self): return json.dumps({BAFieldConstants.OP: BAVocabularyConstants.WS_PING})

    def feed(self, raw):
        try: msg = json.loads(raw)
        except ValueError: return False
        if not isinstance(msg, dict) or msg.get(BAFieldConstants.TOPIC) != self.topic: return False
        d = msg.get(BAFieldConstants.DATA) or {}
        try:
            u = int(d[BAFieldConstants.U]); b = [(float(p), float(q)) for p, q in d.get(BAFieldConstants.B) or []]; a = [(float(p), float(q)) for p, q in d.get(BAFieldConstants.A) or []]
        except (KeyError, TypeError, ValueError): return False
        if msg.get(BAFieldConstants.TYPE) == BAVocabularyConstants.STATE_SNAPSHOT or u == 1: self.bids, self.asks, self.ready = {}, {}, True
        elif not self.ready: return False                                  # a delta before the first snapshot
        elif u != self.u + 1: raise BABookGap(f"{BAPatternConstants.UPDATE_ID}{u}{BAPatternConstants.AFTER}{self.u}")
        for side, levels in ((self.bids, b), (self.asks, a)):
            for p, q in levels:
                if q == 0: side.pop(p, None)
                else: side[p] = q
        self.u = u
        return True

    def top(self, n):
        if not self.ready: return None
        return ([[p, self.bids[p]] for p in sorted(self.bids, reverse=True)[:n]], [[p, self.asks[p]] for p in sorted(self.asks)[:n]])
