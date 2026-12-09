"""The latest edges of every watched market: the board the detectors price against. Wraps BAEvaluationBoard (the arithmetic stays in
engine/monitoring/evaluation); this part owns the ONE instance the engine uses, and the façade hands it out as `memory.board`."""
from ..monitoring.evaluation.BAEvaluationBoard import BAEvaluationBoard
from .BAMemoryPart import BAMemoryPart


class BAQuoteMemory(BAMemoryPart):
    def __init__(self): self.board = BAEvaluationBoard()

    def clear(self):
        self.board.prune([])

    def status(self):
        return dict(quote_markets=len(self.board.edges()))
