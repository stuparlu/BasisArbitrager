import json


from ..common.BABookStream import BABookStream

from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BABinanceBook(BABookStream):
    """`<symbol>@depth20@100ms`: every 100 ms the whole top 20 (no snapshot/diff bookkeeping), on a url that already names the stream."""
    depth = 20

    def __init__(self, symbol): self.url, self.bids, self.asks, self.ready = f"{BAPatternConstants.WSS_STREAM_BINANCE_COM_9443_WS_2}{symbol.lower()}{BAVocabularyConstants.STREAM_DEPTH}", [], [], False

    def feed(self, raw):
        try:
            d = json.loads(raw)
            if not isinstance(d, dict) or BAFieldConstants.BIDS not in d or BAFieldConstants.ASKS not in d: return False
            bids = [[float(p), float(q)] for p, q in d[BAFieldConstants.BIDS]]; asks = [[float(p), float(q)] for p, q in d[BAFieldConstants.ASKS]]
        except (ValueError, TypeError): return False
        self.bids, self.asks, self.ready = bids, asks, True
        return True

    def top(self, n): return (self.bids[:n], self.asks[:n]) if self.ready else None
