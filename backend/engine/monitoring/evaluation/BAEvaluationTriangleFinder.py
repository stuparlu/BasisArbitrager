"""Triangles on ONE exchange, found among the edges the BAEvaluationBoard holds for the markets a user watches.
A triangle is three markets that close a loop A->B->C->A on that venue, each market used once (buying and selling the same market only loses
its spread); it is reported once per direction, from its smallest asset key. Pure: no I/O.
A triangle is priced by `evaluate(compound=True)`: every leg pays the fee of its market and the figure is a gap at the quoted instant, not a profit."""
from .BAEvaluationPricing import evaluate
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ....common.literals.BAEngineLiterals import BAEngineLiterals


def find_triangles(edges, start=None, limit=BAEngineLiterals.SEARCH_LIMIT):
    """-> list of 3-tuples of BAEvaluationEdge (each triangle once per direction). Pass the edges of ONE venue. With `start`, only triangles through that asset,
    rotated so that they start and end in it (the output is then in that asset). `limit` is a guard against a very large board."""
    edges = list(edges); out = []
    by_from = {}
    for e in edges: by_from.setdefault(e.from_asset, []).append(e)
    key = lambda e: (e.venue, e.market_id) if e.market_id is not None else id(e)         # one market = one key, whatever its side
    for a in sorted(by_from):
        for first in by_from[a]:
            b = first.to_asset
            if b <= a: continue                                                          # each triangle is reported from its smallest asset only
            for second in by_from.get(b, ()):
                c = second.to_asset
                if c <= a or c == b: continue
                for third in by_from.get(c, ()):
                    if third.to_asset != a: continue
                    if len({key(first), key(second), key(third)}) != 3: continue
                    path = (first, second, third)
                    if start:
                        i = next((i for i, e in enumerate(path) if e.from_asset == start), None)
                        if i is None: continue
                        path = path[i:] + path[:i]
                    out.append(path)
                    if len(out) >= limit: return out
    return out


def triangle_key(path): return BAPatternConstants.PIPE.join(str(e.market_id) for e in path)


def row(r, now_ms, labels=None, names=None):
    """A BAEvaluationPathResult -> the dict the API returns: path, per-leg market/side/price/size, gross/net bps, executable size and profit in the
    start asset. `labels` = market id -> market label, `names` = asset key -> name to SHOW (a DEX asset key is `chain:address`, so the path would be
    unreadable); a leg keeps its raw from_asset/to_asset keys whatever `names` says."""
    labels, names = labels or {}, names or {}
    show = lambda a: names.get(a, a)
    legs = [dict(market=labels.get(e.market_id, str(e.market_id)), side=e.side, from_asset=e.from_asset, to_asset=e.to_asset, price=(1 / e.rate if e.side == BAVocabularyConstants.BUY else e.rate), size=e.max_in) for e in r.legs]
    size = r.executable_start
    return dict(path=BAPatternConstants.ARROW.join([show(r.legs[0].from_asset)] + [show(e.to_asset) for e in r.legs]), key=triangle_key(r.legs), legs=legs,
                start=r.start_asset, start_label=show(r.start_asset),
                gross_bps=round(r.gross_bps, 3), net_bps=round(r.net_bps, 3), size=None if size is None else round(size, 8), profit=None if size is None else round(size * r.net_bps / 1e4, 8),
                age_s=None if r.oldest_ts is None else max(0, round((now_ms - r.oldest_ts) / 1000, 1)))


def scan(tris, now_ms, min_net_bps, max_rows, labels=None, names=None):
    """-> dict(triangles, checked, stale, best, hit_count, hit_keys, hits, directions). `stale` = a leg's quote is older than its market's limit
    (not priced); `best` = the best priced triangle whatever its net (so 'nothing found' still shows how close it came); `hits` = net >= min_net_bps,
    best first, at most max_rows; `directions` = EVERY priced direction the same way, each flagged `hit`, because one loop earns at most one way round
    (the two directions' products multiply to less than one) and the reverse must still be shown, not dropped."""
    stale = checked = 0; rows = []
    for t in tris:
        r = evaluate(t, now_ms, compound=True)
        if r.problems: stale += 1; continue
        checked += 1; rows.append(r)
    rows.sort(key=lambda r: -r.net_bps)
    hits = [r for r in rows if r.net_bps >= min_net_bps]
    return dict(triangles=len(tris), checked=checked, stale=stale, best=row(rows[0], now_ms, labels, names) if rows else None,
                hit_count=len(hits), hit_keys={triangle_key(r.legs) for r in hits},
                hits=[row(r, now_ms, labels, names) for r in hits[:max_rows]],
                directions=[row(r, now_ms, labels, names) | {BAFieldConstants.HIT: r.net_bps >= min_net_bps} for r in rows[:max_rows]])
