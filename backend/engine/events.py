"""Rising-edge detection for the event log: after the collector filled the QuoteBoard and the triangular tracker ran,
each enabled opportunity answers its current hits; the repository opens, touches or closes rows.

Cross hits are recomputed from the board here (the same `evaluate` the dashboard uses); triangular hits are the tracker's
`hits`, which it already computed with the same evaluator.
"""
from itertools import product

from ..repository import events
from .graph import board, evaluate
from .triangular import triangular as tracker


def _market_label(m):
    return f"{m['exchange']} {m.get('market_symbol') or (m.get('base_symbol', '') + '/' + m.get('quote_symbol', ''))}"


def _cross_hits(o, now_ms):
    """Routes of a cross opportunity whose net is at or above its level, best first."""
    sides = []
    for m in o.markets():
        es = board.get(m["exchange"], m["id"])
        buy = next((e for e in es if e.side == "buy"), None)
        sell = next((e for e in es if e.side == "sell"), None)
        if buy and sell: sides.append((m, buy, sell))
    labels = {m["id"]: _market_label(m) for m, _, _ in sides}
    hits = []
    for (a, buy, _), (b, _, sell) in product(sides, sides):
        if a["id"] == b["id"]: continue
        r = evaluate((buy, sell), now_ms)
        if not r.ok or r.net_bps < o.min_net_bps: continue
        hits.append(dict(label=f"{labels[a['id']]} → {labels[b['id']]}", net_bps=round(r.net_bps, 3),
                         size=None if r.executable_start is None else round(r.executable_start, 12), size_asset=r.start_asset,
                         legs=[dict(market=labels.get(e.market_id, str(e.market_id)), side=e.side,
                                    price=round(1 / e.rate if e.side == "buy" else e.rate, 12), fee_bps=e.fee_bps, gas_bps=e.gas_bps)
                               for e in r.legs],
                         fees_bps=[round(e.fee_bps + e.gas_bps, 3) for e in r.legs]))
    return sorted(hits, key=lambda h: -h["net_bps"])


def _triangular_hits(o):
    """The tracker's stored hits for one triangular opportunity (already filtered by its level)."""
    res = tracker.result(o.id) or {}
    return [dict(label=h.get("path") or str(h.get("key")), net_bps=h["net_bps"], size=h.get("size"),
                 size_asset=h.get("start"), legs=h.get("legs") or [], fees_bps=[]) for h in res.get("hits") or []]


def detect(opportunities, now_ms):
    """One pass of the event log; closes events of opportunities no longer watched. Never raises: a bad row must not stop a collector cycle."""
    events.close_unwatched([o.id for o in opportunities], now_ms)
    for o in opportunities:
        try:
            hits = _triangular_hits(o) if o.type == "triangular" else _cross_hits(o, now_ms)
            events.sync(o.id, o.user_id, o.type, hits, now_ms)
        except Exception: pass                                     # the log is a by-product: a failed row is retried next cycle
