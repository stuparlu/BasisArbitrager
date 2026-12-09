"""Triangles on ONE exchange, found among the edges the BAQuoteBoard already holds for the markets a user watches (the same board and the same
`find_cycles` the DEX cycles use; only the venue restriction and the 3-leg length are new). Pure: no I/O.
A triangle is priced by `evaluate(compound=True)`: every leg pays the fee of its market and the figure is a gap at the quoted instant, not a profit."""
from .BACycleFinder import find_cycles
from .BAEvaluator import evaluate
from ...common.constants.BAPatternConstants import BAPatternConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...common.literals.BAEngineLiterals import BAEngineLiterals


def find_triangles(edges, start=None, limit=BAEngineLiterals.SEARCH_LIMIT):
    """-> list of 3-tuples of BAEdge (each triangle once per direction). Pass the edges of ONE venue. With `start`, only triangles through that asset,
    rotated so that they start and end in it (the output is then in that asset)."""
    out = []
    for c in find_cycles(edges, 3, limit):
        if len(c) != 3: continue
        if start:
            i = next((i for i, e in enumerate(c) if e.from_asset == start), None)
            if i is None: continue
            c = c[i:] + c[:i]
        out.append(c)
    return out


def triangle_key(path): return BAPatternConstants.PIPE.join(str(e.market_id) for e in path)


def row(r, now_ms, labels=None):
    """A BAPathResult -> the dict the API returns: path, per-leg market/side/price/size, gross/net bps, executable size and profit in the start asset."""
    labels = labels or {}
    legs = [dict(market=labels.get(e.market_id, str(e.market_id)), side=e.side, from_asset=e.from_asset, to_asset=e.to_asset, price=(1 / e.rate if e.side == BAVocabularyConstants.BUY else e.rate), size=e.max_in) for e in r.legs]
    size = r.executable_start
    return dict(path=BAPatternConstants.ARROW.join([r.legs[0].from_asset] + [e.to_asset for e in r.legs]), key=triangle_key(r.legs), legs=legs, start=r.start_asset,
                gross_bps=round(r.gross_bps, 3), net_bps=round(r.net_bps, 3), size=None if size is None else round(size, 8), profit=None if size is None else round(size * r.net_bps / 1e4, 8),
                age_s=None if r.oldest_ts is None else max(0, round((now_ms - r.oldest_ts) / 1000, 1)))


def scan(tris, now_ms, min_net_bps, max_rows, labels=None):
    """-> dict(triangles, checked, stale, best, hit_count, hit_keys, hits). `stale` = a leg's quote is older than its market's limit (not priced);
    `best` = the best priced triangle whatever its net (so 'nothing found' still shows how close it came); `hits` = net >= min_net_bps, best first, at most max_rows."""
    stale = checked = 0; best = None; hits = []
    for t in tris:
        r = evaluate(t, now_ms, compound=True)
        if r.problems: stale += 1; continue
        checked += 1
        if best is None or r.net_bps > best.net_bps: best = r
        if r.net_bps >= min_net_bps: hits.append(r)
    hits.sort(key=lambda r: -r.net_bps)
    return dict(triangles=len(tris), checked=checked, stale=stale, best=row(best, now_ms, labels) if best else None, hit_count=len(hits),
                hit_keys={triangle_key(r.legs) for r in hits}, hits=[row(r, now_ms, labels) for r in hits[:max_rows]])
