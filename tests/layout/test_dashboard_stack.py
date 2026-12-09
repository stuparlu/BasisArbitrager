"""Dashboard card: the markets table on top and the routes table (Buy / Sell / Gross bps / Net bps / Coins) BELOW it, full width, with a clear space between them
(user request), and no horizontal scrollbar on a normal desktop width, where the DEX columns (Route, Impact, Gas) used to push the markets table into one."""
import pytest

GEOMETRY = """() => [...document.querySelectorAll('main .card')].filter(c => c.querySelector('.table-wrap') && c.querySelectorAll('.table-wrap').length >= 2 && c.innerText.includes('Gross bps')).map(c => {
  const [m, r] = [...c.querySelectorAll('.table-wrap')].map(w => { const b = w.getBoundingClientRect(); return {l: b.left, r: b.right, t: b.top, b: b.bottom, over: w.scrollWidth - w.clientWidth}; });
  return {m, r, cardL: c.getBoundingClientRect().left, cardR: c.getBoundingClientRect().right};
})"""


@pytest.mark.parametrize("width", [1292, 1440, 1680])
@pytest.mark.skip(reason="STALE: frontend rework in progress — the dashboard cards moved to the Opportunities views; re-enable with that work")
def test_routes_sit_below_the_markets_with_a_gap(open_page, width):
    page, errors = open_page(width=width)
    page.evaluate("location.hash = '#arbitrage/dashboard'"); page.wait_for_selector(".table-wrap", timeout=10000); page.wait_for_timeout(600)
    cards = page.evaluate(GEOMETRY); assert cards, "no dashboard card with both tables"
    for c in cards:
        assert c["r"]["t"] >= c["m"]["b"] + 20, f"the routes table must start at least 20 px below the markets table: {c}"
        assert abs(c["m"]["l"] - c["r"]["l"]) < 1 and abs(c["m"]["r"] - c["r"]["r"]) < 1, f"both tables use the full card width: {c}"
        if width >= 1680: assert c["m"]["over"] <= 1 and c["r"]["over"] <= 1, f"a scrollbar at {width} px: {c}"          # narrower than the DEX columns need: the table scrolls inside its own wrapper
    assert not errors, errors


@pytest.mark.skip(reason="STALE: frontend rework in progress — the dashboard cards moved to the Opportunities views; re-enable with that work")
def test_a_narrow_screen_scrolls_each_table_inside_its_own_wrapper(open_page):
    page, errors = open_page(width=380)
    page.evaluate("location.hash = '#arbitrage/dashboard'"); page.wait_for_selector(".table-wrap", timeout=10000); page.wait_for_timeout(600)
    for c in page.evaluate(GEOMETRY): assert c["m"]["over"] > 20 and c["r"]["t"] >= c["m"]["b"] + 20 and c["m"]["r"] <= c["cardR"] + 1, c
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "the page itself must not scroll sideways"
    assert not errors, errors
