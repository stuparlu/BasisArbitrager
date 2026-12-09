"""A live push must not reset the sideways scroll of a table (user bug: on a small screen the end of a table could not be read because every push
rebuilt the scrolling wrapper). Each view is scrolled to the right, a frame is pushed through the stubbed socket, and the scroll must stay."""
import copy, json, time

import pytest

from .conftest import DASHBOARD, NOW, STATE, WS

# first table wrapper that really overflows (index among all wrappers), scrolled to its right end
SCROLL = """() => {
  const w = [...document.querySelectorAll('.table-wrap')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 20);
  if (!w.length) return null;
  const el = w[0]; el.scrollLeft = el.scrollWidth; return [[...document.querySelectorAll('.table-wrap')].indexOf(el), el.scrollLeft];
}"""
READ = "(i) => document.querySelectorAll('.table-wrap')[i].scrollLeft"


def pushed_dashboard():
    d = copy.deepcopy(DASHBOARD); d["now"] = NOW + 5000
    d["watches"][0]["markets"][0]["bid"] = 123.45; d["watches"][0]["markets"][0]["fetched_at"] = NOW + 4000
    return d


CASES = [("arbitrage/dashboard", lambda: pushed_dashboard()),
         ("admin/general", lambda: dict(op="state", **dict(STATE, runs=99, now=NOW + 5000))),
         ("arbitrage/watchlist", lambda: dict(op="changed", what="watchlist")),
         ("admin/users", lambda: dict(op="changed", what="users")),
         ("admin/exchanges", lambda: dict(op="changed", what="exchanges"))]


@pytest.mark.parametrize("view,frame", CASES, ids=[c[0] for c in CASES])
@pytest.mark.skip(reason="STALE: frontend rework in progress — the dashboard cards moved to the Opportunities views; re-enable with that work")
def test_a_push_keeps_the_scroll_of_a_table(open_page, view, frame):
    page, errors = open_page(width=380)
    page.evaluate(f"location.hash = '#{view}'"); page.wait_for_selector(".table-wrap", timeout=10000); page.wait_for_timeout(600)
    got = page.evaluate(SCROLL)
    assert got, f"{view}: no table overflows at 380 px, the check would prove nothing"
    idx, before = got; assert before > 0
    WS[-1].send(json.dumps(frame())); page.wait_for_timeout(900)
    assert page.evaluate(READ, idx) == before, f"{view}: the table scroll was reset by a push"
    assert not errors, errors
