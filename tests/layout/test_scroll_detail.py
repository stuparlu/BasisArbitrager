"""Two more views whose data is pushed must not lose the scroll position or what the user typed: the markets of a pair (Pairs & markets) and the live order book.
The same user bug as test_scroll.py: on a small screen every push rebuilt the table, so the end of it could not be read."""
import copy, json

from .conftest import NOW, PAIRS, WS

SCROLL_ALL = """() => { const out = {}; document.querySelectorAll('.table-wrap, .scroll-x').forEach((e, i) => { if (e.offsetParent && e.scrollWidth > e.clientWidth + 20) { e.scrollLeft = e.scrollWidth; out[i] = e.scrollLeft; } }); return out; }"""
READ_ALL = """() => { const out = {}; document.querySelectorAll('.table-wrap, .scroll-x').forEach((e, i) => { out[i] = e.scrollLeft; }); return out; }"""


def open_markets(open_page, width=380):
    page, errors = open_page(width=width)
    page.evaluate("location.hash = '#arbitrage/pairs'"); page.wait_for_selector(".table-wrap", timeout=10000); page.wait_for_timeout(500)
    page.get_by_role("button", name="Markets").first.click(); page.wait_for_selector("text=Markets of BTC/USDT", timeout=5000); page.wait_for_timeout(300)
    return page, errors


def test_a_push_keeps_the_scroll_and_the_typed_text_of_the_markets_card(open_page):
    page, errors = open_markets(open_page)
    wrap = page.locator(".table-wrap", has_text="Taker fee")
    assert wrap.evaluate("e => e.scrollWidth > e.clientWidth + 20"), "the markets table does not overflow at 380 px: the check would prove nothing"
    fee = page.locator("label:has-text('Fee bps (blank = default)') input"); fee.fill("7.5")                                                         # the 'Fee bps' of the add-market form
    wrap.evaluate("e => { window.__wrap = e; e.scrollLeft = e.scrollWidth; }"); before = wrap.evaluate("e => e.scrollLeft"); assert before > 0
    WS[-1].send(json.dumps(dict(op="changed", what="pairs"))); page.wait_for_timeout(900)
    assert wrap.evaluate("e => e === window.__wrap"), "the scrolling wrapper was replaced by the push"
    assert wrap.evaluate("e => e.scrollLeft") == before, "the markets table scroll was reset by a push"
    assert fee.input_value() == "7.5", "what the user typed into the add-market form was thrown away by a push"
    assert not errors, errors


def test_the_markets_card_follows_changed_data(open_page, monkeypatch):
    from . import conftest
    page, errors = open_markets(open_page, width=1100)
    assert page.locator(".table-wrap", has_text="Taker fee").locator("tbody tr").count() == len(PAIRS[0]["markets"])
    monkeypatch.setitem(conftest.ROUTES, "pairs", [dict(PAIRS[0], markets=PAIRS[0]["markets"][:1]), PAIRS[1]])
    WS[-1].send(json.dumps(dict(op="changed", what="markets"))); page.wait_for_timeout(900)
    assert page.locator(".table-wrap", has_text="Taker fee").locator("tbody tr").count() == 1, "a changed market list must reach the open card"
    assert not errors, errors


def book(levels=25, bid=100.0):
    bids = [[bid - i * 0.5, 1.0 + i] for i in range(levels)]; asks = [[bid + 1 + i * 0.5, 1.0 + i] for i in range(levels)]
    return dict(op="book", market_id=1, kind="orderbook", ts=NOW, cached=False, bids=bids, asks=asks, now=NOW,
                market=dict(pair="BTC/USDT", exchange="binance", market_type="spot", market_symbol="BTCUSDT"), summary=dict(bid=bids[0][0], ask=asks[0][0], mid=bid + 0.5, spread_bps=99.0))


def test_a_pushed_book_keeps_the_scroll_and_the_table(open_page):
    page, errors = open_page(width=380, height=500)
    page.evaluate("location.hash = '#arbitrage/live'"); page.wait_for_selector("h1:text('Live market')", timeout=10000); page.wait_for_timeout(900)
    WS[-1].send(json.dumps(book())); page.wait_for_selector("table.bk", timeout=5000)
    page.evaluate("document.querySelector('table.bk').closest('main, body').scrollTop = 0")
    sizes = page.evaluate("""() => { const t = document.querySelector('table.bk'); t.__mark = 1; const out = []; for (let e = t.parentElement; e; e = e.parentElement) if (e.scrollHeight > e.clientHeight + 20 || e.scrollWidth > e.clientWidth + 20) out.push(e.tagName + '.' + e.className); return out; }""")
    page.evaluate("""() => { for (const e of [document.scrollingElement, ...document.querySelectorAll('*')]) { if (e.scrollHeight > e.clientHeight + 20) e.scrollTop = 150; if (e.scrollWidth > e.clientWidth + 20 && e.clientWidth) e.scrollLeft = 40; } }""")
    snap = lambda: page.evaluate("() => [...[document.scrollingElement, ...document.querySelectorAll('*')].filter(e => e.scrollTop || e.scrollLeft).map(e => [e.tagName + '.' + e.className, e.scrollTop, e.scrollLeft])]")
    before = snap(); assert before, f"nothing scrolls at 380x500 ({sizes}): the check would prove nothing"
    WS[-1].send(json.dumps(book(bid=101.0))); page.wait_for_timeout(700)
    assert page.evaluate("document.querySelector('table.bk').rows[0].cells[0].nextElementSibling !== null") and page.locator("table.bk tr.mid td").inner_text().startswith("mid 101.5"), "the new book was not drawn"
    assert snap() == before, "the page / book scroll was reset by a pushed book"
    assert page.evaluate("!!document.querySelector('table.bk').__mark"), "the book table was rebuilt instead of updated in place"
    assert not errors, errors
