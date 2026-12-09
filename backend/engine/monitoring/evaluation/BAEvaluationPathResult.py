"""The path evaluator: net result of a closed cycle of edges at their quoted instant. A pure function, no network, no database.
A cross-venue gap is a cycle of 2 edges (buy the base on A at its ask, sell it on B at its bid), a triangle on one exchange 3 edges, a DEX cycle the
same with swap-quote edges. Rules: the cycle must close; fees and gas of every edge are costs; an edge too old (or legs too far apart in time) is
reported as a problem, not hidden; the executable size is the smallest quoted size along the way. Legs are not atomic: the figure is the gross
opportunity at the quoted instant, never profit."""
from typing import NamedTuple

from .BAEvaluationEdge import BAEvaluationEdge



class BAEvaluationPathResult(NamedTuple):
    start_asset: str
    gross_bps: float                       # before any fee or gas
    net_bps: float                         # after fees and gas
    executable_start: float | None         # most of the start asset the thinnest quote lets through; None when a size is unknown
    oldest_ts: int | None
    skew_ms: int | None                    # newest minus oldest leg timestamp (None when a leg has no timestamp)
    problems: tuple[str, ...]              # 'stale:<venue>' / 'skew'; empty = usable
    legs: tuple[BAEvaluationEdge, ...]

    @property
    def ok(self): return not self.problems
