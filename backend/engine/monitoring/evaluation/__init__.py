"""The shared model of the arbitrage calculations, one concern per file: assets and edges (BAEvaluationEdge.py), the in-memory
latest-edges board (BAEvaluationBoard.py), pricing one closed path and its result (BAEvaluationPricing.py, BAEvaluationPathResult.py), and
the triangle search (BAEvaluationTriangleFinder.py). Pure data and arithmetic: no I/O, no database."""
from .BAEvaluationBoard import BAEvaluationBoard
from .BAEvaluationEdge import BAEvaluationEdge, asset_key, buy_edge, market_assets, market_edges, market_leg, market_names, sell_edge
from .BAEvaluationPricing import evaluate
from .BAEvaluationPathResult import BAEvaluationPathResult
from .BAEvaluationTriangleFinder import find_triangles
