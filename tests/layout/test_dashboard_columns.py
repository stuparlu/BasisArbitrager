"""Cards of the dashboard must line up: the same column of the market table (and of the route table) has the same edges in every watch card,
whatever the numbers in it (user bug: columns were ~5 px apart between the BTC/USDT and the ETH/BTC card)."""
import copy, json

import pytest

from .conftest import DASHBOARD, NOW, WS

EDGES = """() => [...document.querySelectorAll('main .card table')].map(t => [...t.querySelectorAll('th')].map(th => { const r = th.getBoundingClientRect(); return [Math.round(r.left * 10) / 10, Math.round(r.right * 10) / 10]; }))"""


@pytest.mark.parametrize("width", [1100, 1292, 1680])
@pytest.mark.skip(reason="STALE: frontend rework in progress — the dashboard cards moved to the Opportunities views; re-enable with that work")
def test_dashboard_columns_line_up_between_cards(open_page, width):
    page, errors = open_page(width=width)
    page.evaluate("location.hash = '#arbitrage/dashboard'"); page.wait_for_selector(".table-wrap", timeout=10000)
    d = copy.deepcopy(DASHBOARD); w2 = copy.deepcopy(d["watches"][0]); w2["id"] = 2; w2["pair"] = "ETH/BTC"
    for m in w2["markets"]: m.update(bid=0.03054, ask=0.03055, bid_depth=24.279, ask_depth=21.72)
    w2["routes"][0].update(buy="bybit spot with a much longer name", coins=15.2865)
    d["watches"].append(w2)
    WS[-1].send(json.dumps(d)); page.wait_for_timeout(800)
    t = page.evaluate(EDGES); assert len(t) == 5, t                                          # 2 cards x (markets, routes) + the DEX cycles card
    assert [len(r) for r in t[4:]] == [6], "the cycles table has Path, Net, Gross, Size, Legs, Age"
    assert t[0] == t[2], f"market table columns differ between cards: {t[0]} vs {t[2]}"
    assert t[1] == t[3], f"route table columns differ between cards: {t[1]} vs {t[3]}"
    assert not errors, errors
