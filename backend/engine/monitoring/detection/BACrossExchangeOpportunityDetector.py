"""Cross-exchange detection: every ordered pair of the opportunity's markets is a route (buy the base on one venue, sell it on
another); a route counts when its net, after both venues' fees and gas, is at or above the opportunity's level. Priced from the
BAEvaluationBoard the scheduler just filled, so detection costs no network call; the same `evaluate` the dashboard uses does the maths.
Stateless: the answer follows from the board, nothing is kept between cycles."""
from itertools import product

from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...memory import memory
from ..evaluation import evaluate
from .BAOpportunityDetector import BAOpportunityDetector


class BACrossExchangeOpportunityDetector(BAOpportunityDetector):
    def hits(self, opportunity, now_ms):
        """Routes of a cross opportunity whose net is at or above its level, best first."""
        sides = []
        for m in opportunity.markets():
            edges = memory.board.get(m[BAFieldConstants.EXCHANGE], m[BAFieldConstants.ID])
            buy = next((e for e in edges if e.side == BAVocabularyConstants.BUY), None)
            sell = next((e for e in edges if e.side == BAVocabularyConstants.SELL), None)
            if buy and sell: sides.append((m, buy, sell))
        labels = {m[BAFieldConstants.ID]: BACrossExchangeOpportunityDetector.label(m) for m, _, _ in sides}
        hits = []
        for (a, buy, _), (b, _, sell) in product(sides, sides):
            if a[BAFieldConstants.ID] == b[BAFieldConstants.ID]: continue
            r = evaluate((buy, sell), now_ms)
            if not r.ok or r.net_bps < opportunity.min_net_bps: continue
            hits.append(dict(label=f"{labels[a[BAFieldConstants.ID]]}{BAPatternConstants.ARROW}{labels[b[BAFieldConstants.ID]]}", net_bps=round(r.net_bps, 3),
                             size=None if r.executable_start is None else round(r.executable_start, 12), size_asset=r.start_asset,
                             legs=[dict(market=labels.get(e.market_id, str(e.market_id)), side=e.side,
                                        price=round(1 / e.rate if e.side == BAVocabularyConstants.BUY else e.rate, 12), fee_bps=e.fee_bps, gas_bps=e.gas_bps)
                                   for e in r.legs],
                             fees_bps=[round(e.fee_bps + e.gas_bps, 3) for e in r.legs]))
        return sorted(hits, key=lambda h: -h[BAFieldConstants.NET_BPS])

    @staticmethod
    def label(m):
        """`Bybit BTC/USDC` — how a market is named in a hit (the venue name capitalised, the symbols as stored)."""
        return f"{m[BAFieldConstants.EXCHANGE]}{BAPatternConstants.SPACE}{m.get(BAFieldConstants.MARKET_SYMBOL) or (m.get(BAFieldConstants.BASE_SYMBOL, BAPatternConstants.EMPTY) + BAPatternConstants.SLASH + m.get(BAFieldConstants.QUOTE_SYMBOL, BAPatternConstants.EMPTY))}"


cross = BACrossExchangeOpportunityDetector()
