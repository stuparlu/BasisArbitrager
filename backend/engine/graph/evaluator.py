"""The path evaluator: net result of a closed cycle of edges at their quoted instant. A pure function, no network, no database.
A cross-venue gap is a cycle of 2 edges (buy the base on A at its ask, sell it on B at its bid), a triangle on one exchange 3 edges, a DEX cycle the
same with swap-quote edges. Rules: the cycle must close; fees and gas of every edge are costs; an edge too old (or legs too far apart in time) is
reported as a problem, not hidden; the executable size is the smallest quoted size along the way. Legs are not atomic: the figure is the gross
opportunity at the quoted instant, never profit."""
from typing import NamedTuple

from .edge import Edge
from ...strings import T
from ...util.errors import BadRequest


class PathResult(NamedTuple):
    start_asset: str
    gross_bps: float                       # before any fee or gas
    net_bps: float                         # after fees and gas
    executable_start: float | None         # most of the start asset the thinnest quote lets through; None when a size is unknown
    oldest_ts: int | None
    skew_ms: int | None                    # newest minus oldest leg timestamp (None when a leg has no timestamp)
    problems: tuple[str, ...]              # 'stale:<venue>' / 'skew'; empty = usable
    legs: tuple[Edge, ...]

    @property
    def ok(self): return not self.problems


def evaluate(path, now_ms=None, *, max_skew_ms=None, compound=False) -> PathResult:
    """path: edges in order, the first starting at the asset the last ends at.
    compound=False (the dashboard, history and reports): net = gross - sum of (fee + gas) bps, the convention every stored report was made with.
    compound=True (triangles): net = gross * product of (1 - cost) - 1, each leg paying its cost on what it handles.
    `now_ms` switches the age check on (an edge older than its max_age_ms is a problem); `max_skew_ms` the spread between leg timestamps."""
    path = tuple(path)
    if not path: raise BadRequest(T.errors.graph.emptyPath)
    for a, b in zip(path, path[1:]):
        if a.to_asset != b.from_asset: raise BadRequest(T.errors.graph.notConnected, a=a.to_asset, b=b.from_asset)
    if path[0].from_asset != path[-1].to_asset: raise BadRequest(T.errors.graph.notClosed, a=path[0].from_asset, b=path[-1].to_asset)
    mult, scale, cap, costs, kept = 1.0, 1.0, float("inf"), 0.0, 1.0
    unknown = False
    for e in path:
        if e.rate <= 0: raise BadRequest(T.errors.graph.noRate, a=e.from_asset, b=e.to_asset, venue=e.venue)
        if e.max_in is None: unknown = True
        else: cap = min(cap, e.max_in / scale)                 # `scale` = how much of e.from_asset one unit of the start asset has become
        scale *= e.rate; mult *= e.rate
        c = e.fee_bps + e.gas_bps; costs += c; kept *= 1 - c / 1e4
    gross = (mult - 1) * 1e4
    net = (mult * kept - 1) * 1e4 if compound else gross - costs
    stamps = [e.ts for e in path]; known = None not in stamps
    skew = (max(stamps) - min(stamps)) if known else None
    problems = []
    if now_ms is not None:
        problems += [f"stale:{e.venue}" for e in path if e.max_age_ms and e.ts is not None and now_ms - e.ts > e.max_age_ms]
    if max_skew_ms is not None and skew is not None and skew > max_skew_ms: problems.append("skew")
    return PathResult(path[0].from_asset, gross, net, None if unknown else cap, min((s for s in stamps if s is not None), default=None), skew, tuple(problems), path)
