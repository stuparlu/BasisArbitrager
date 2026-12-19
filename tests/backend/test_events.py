"""The opportunity event log: a rising edge of BOTH opportunity types (cross-exchange and triangular) is written and listed,
closes on a dip, and counts as unread until marked seen."""
from backend.engine import memory, triangular
from backend.engine.monitoring.recording.BAOpportunityEventRecorder import BAOpportunityEventRecorder
from backend.engine.monitoring.orchestrator import scheduler
from backend.repository import BAQuotesRepository as quotes
from . import helpers as H


def quote(bid, ask, size=1.0): return dict(bid=bid, ask=ask, price=(bid + ask) / 2, bid_depth=size, ask_depth=size)


def world(client):
    """bybit BTC/USDT + ETH/USDT + ETH/BTC (a loop) and binance BTC/USDT, with one cross and one triangular opportunity."""
    bybit, binance = H.exchange("bybit"), H.exchange("binance")
    p1 = H.pair("BTC", "USDT", [(bybit.id, "spot", "BTCUSDT", 10.0), (binance.id, "spot", "BTCUSDT", 10.0)])
    p2 = H.pair("ETH", "USDT", [(bybit.id, "spot", "ETHUSDT", 10.0)])
    p3 = H.pair("ETH", "BTC", [(bybit.id, "spot", "ETHBTC", 10.0)])
    H.watch(p1.id, [bybit.id, binance.id], min_gap=20.0)
    bybit_btc, binance_btc, eth_usdt, eth_btc = p1.markets[0].id, p1.markets[1].id, p2.markets[0].id, p3.markets[0].id
    s, created = client.post("/api/triangular", dict(user_id=1, exchange_id=bybit.id, market_ids=[bybit_btc, eth_btc, eth_usdt], min_net_bps=50.0))
    assert s == 200, created
    return dict(bybit_btc=bybit_btc, binance_btc=binance_btc, eth_usdt=eth_usdt, eth_btc=eth_btc)


def put_board(w, ts, open_=True):
    """What the scheduler does with fresh quotes: the markets' edges on the board. open_=False makes both opportunities fail."""
    scheduler._board(quotes.get_market(w["bybit_btc"]), quote(99.9, 100.0), ts)
    scheduler._board(quotes.get_market(w["binance_btc"]), quote(100.5, 100.6) if open_ else quote(99.5, 99.6), ts)
    scheduler._board(quotes.get_market(w["eth_btc"]), quote(0.0999, 0.1), ts)
    scheduler._board(quotes.get_market(w["eth_usdt"]), quote(11.0, 11.1) if open_ else quote(9.0, 12.0), ts)


def cycle(ts):
    """One monitoring pass for the event recorder: the board is filled already; refresh the opportunities and run the detector."""
    scheduler.refresh(); triangular.run(ts)
    BAOpportunityEventRecorder.detect(memory.opportunities(), ts)


def test_events_record_and_close_both_opportunity_types(client):
    w = world(client); ts = H.now_ms()
    put_board(w, ts, True); cycle(ts)
    s, d = client.get("/api/events?user_id=1")
    assert s == 200 and d["unread"] == 2 and len(d["events"]) == 2
    by = {e["type"]: e for e in d["events"]}
    assert set(by) == {"cross", "triangular"}
    assert by["cross"]["label"] == "bybit BTCUSDT → binance BTCUSDT" and by["cross"]["ended_at"] is None
    assert by["triangular"]["label"] == "USDT → BTC → ETH → USDT" and by["triangular"]["size_asset"] == "USDT"
    assert by["triangular"]["ended_at"] is None and by["triangular"]["net_bps_start"] > 50
    assert client.post("/api/events/seen", {"user_id": 1})[1]["unread"] == 0

    ts2 = ts + 10_000
    put_board(w, ts2, False); cycle(ts2)
    s, d = client.get("/api/events?user_id=1")
    assert len(d["events"]) == 2 and all(e["ended_at"] == ts2 for e in d["events"])

    ts3 = ts2 + 10_000
    put_board(w, ts3, True); cycle(ts3)
    s, d = client.get("/api/events?user_id=1")
    assert len(d["events"]) == 4 and sum(e["ended_at"] is None for e in d["events"]) == 2 and d["unread"] == 2


def _sync(ts):
    """The recorder's own loop, keeping what sync returns: {opportunity type: the events this pass opened}."""
    from backend.engine.monitoring.detection.BACrossExchangeOpportunityDetector import cross
    from backend.engine.monitoring.detection.BATriangularOpportunityDetector import triangular as tri
    from backend.repository import BAEventsRepository as events
    out = {}
    for o in memory.opportunities():
        d = tri if o.type == "triangular" else cross
        out[o.type] = events.sync(o.id, o.user_id, o.type, d.hits(o, ts), ts)
    return out


def test_sync_returns_only_the_events_it_opened(client):
    w = world(client); ts = H.now_ms()
    put_board(w, ts, True); scheduler.refresh(); triangular.run(ts)
    opened = _sync(ts)
    assert set(opened) == {"cross", "triangular"} and all(len(v) == 1 for v in opened.values())
    cross_event, tri_event = opened["cross"][0], opened["triangular"][0]
    assert cross_event["label"] == "bybit BTCUSDT → binance BTCUSDT" and cross_event["user_id"] == 1
    assert cross_event["started_at"] == ts and cross_event["ended_at"] is None and cross_event["seen"] == 0
    assert isinstance(cross_event["legs"], list) and isinstance(cross_event["fees_bps"], list)
    assert tri_event["label"] == "USDT → BTC → ETH → USDT" and tri_event["started_at"] == ts and tri_event["size_asset"] == "USDT"
    first_ids = {cross_event["id"], tri_event["id"]}

    assert _sync(ts) == {"cross": [], "triangular": []}                     # the same hits touch the open rows: nothing opened
    ts2 = ts + 10_000
    put_board(w, ts2, False); scheduler.refresh(); triangular.run(ts2)
    assert _sync(ts2) == {"cross": [], "triangular": []}                    # the close cycle opens nothing
    ts3 = ts2 + 10_000
    put_board(w, ts3, True); scheduler.refresh(); triangular.run(ts3)
    again = _sync(ts3)
    assert all(len(v) == 1 for v in again.values())
    assert {e["id"] for v in again.values() for e in v}.isdisjoint(first_ids)             # re-opened rows have new ids
