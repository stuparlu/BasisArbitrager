"""DEX cycles: closed paths through the DEX markets a user watches, priced on the shared evaluator from the QuoteBoard (no request is made here).
A 2-cycle is 'buy a token on one DEX, sell it on another' at TOKEN level (the same address on the same chain), a 3-cycle a triangle through three markets.
Legs are not atomic and the quotes are those of the last collector cycle: the figure is the gross opportunity at that instant, never profit."""
import time

from ..engine.graph import board, evaluate, find_cycles
from ..repository import quotes, settings, tokens, watchlist


def _symbols():
    return {f"{t.chain}:{t.address}": t.symbol for t in tokens.list_all()}


def dex_cycles(user_id, now_ms=None):
    """The best cycles (by net bps, compounded costs) through the user's watched DEX markets, at most `cycles.max_rows`; stale quotes are left out."""
    now_ms = now_ms or int(time.time() * 1000)
    seen, edges = set(), []
    for w in watchlist.list_all(user_id):
        for m in quotes.markets_with_quotes(w.pair_id):
            if m["market_type"] == "dex" and m["exchange_id"] in w.exchange_ids and m["id"] not in seen:
                seen.add(m["id"]); edges += board.get(m["exchange"], m["id"])
    if len(seen) < 2: return []
    names = _symbols(); sym = lambda a: names.get(a, a.rsplit(":", 1)[-1][:6])
    rows = []
    for path in find_cycles(edges, settings.value("cycles.max_len")):
        r = evaluate(path, now_ms, compound=True)
        if not r.ok: continue
        rows.append(dict(path=" → ".join([sym(path[0].from_asset)] + [f"{sym(e.to_asset)} ({e.venue})" for e in path]), start=sym(r.start_asset), legs=len(path),
                         gross_bps=round(r.gross_bps, 2), net_bps=round(r.net_bps, 2), size=None if r.executable_start is None else round(r.executable_start, 6),
                         age_s=None if r.oldest_ts is None else max(0, round((now_ms - r.oldest_ts) / 1000))))
    return sorted(rows, key=lambda x: -x["net_bps"])[:settings.value("cycles.max_rows")]
