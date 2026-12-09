"""Cycle finder: every closed path of 2..max_len edges through a set of edges. Pure (no I/O); the evaluator then prices each path.
A cycle is reported once: it starts at its smallest asset key and passes every other asset once. A market is used at most once per cycle (buying and
selling the same market only loses its spread), so a 2-cycle is 'buy on one market, sell on another' (the cross-venue gap, at token level) and a 3-cycle
is a triangle through three markets."""
from ...common.literals.BAEngineLiterals import BAEngineLiterals


def find_cycles(edges, max_len=BAEngineLiterals.SEARCH_MAX_LEN, limit=BAEngineLiterals.SEARCH_LIMIT):
    """-> list of tuples of BAEdge. `limit` stops the search (a guard against a very large board), the first `limit` cycles found are returned."""
    edges = list(edges); out = []
    by_from = {}
    for e in edges: by_from.setdefault(e.from_asset, []).append(e)
    key = lambda e: (e.venue, e.market_id) if e.market_id is not None else id(e)         # one market = one key, whatever its side
    for start in sorted(by_from):
        stack = [((), frozenset(), start)]                                              # (edges so far, market keys used, current asset)
        while stack:
            path, used, here = stack.pop()
            for e in by_from.get(here, ()):
                k = key(e)
                if k in used: continue
                if e.to_asset == start and path: out.append(path + (e,))
                elif e.to_asset > start and len(path) + 1 < max_len and not any(p.from_asset == e.to_asset for p in path):
                    stack.append((path + (e,), used | {k}, e.to_asset))
                if len(out) >= limit: return out
    return out
