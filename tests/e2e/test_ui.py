"""The UI in a real browser (headless Chromium in this image) against the running stack: the Websocket switch of Admin > Exchanges, the Live feeds card of
Admin > Overview, and a dashboard that moves by push."""
import re, time

import pytest

playwright = pytest.importorskip("playwright.sync_api")
from conftest import BASE

CHROMIUM = "/usr/bin/chromium"


@pytest.fixture()
def page(stack):
    with playwright.sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox", "--disable-dev-shm-usage"])
        pg = b.new_page(viewport={"width": 1400, "height": 900}); pg.requests, pg.errors = [], []
        pg.on("request", lambda r: pg.requests.append(r.method + " " + r.url.replace(BASE, ""))); pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(BASE + "/"); pg.fill("input[type=text], input[name=login]", stack.name); pg.fill("input[type=password]", stack.pw); pg.keyboard.press("Enter")
        pg.wait_for_selector("text=Dashboard", timeout=20000)
        try: yield pg
        finally: b.close()
        assert pg.errors == [], pg.errors


def test_feeds_in_the_ui(stack, page):
    exchanges = {e["name"]: e for e in stack.get("exchanges") if e["streamable"]}
    if not exchanges or not stack.get("watchlist"): pytest.skip("needs a streamable exchange and a watched market")
    stack.feeds_off()                                                        # start from 'every feed off' whatever the stack was doing (restored at the end)
    stack.call("post", "collector", json={"collecting": True}); stack.call("patch", "settings", json={"values": {"collector.interval_s": 5}})
    # ---- Admin > Exchanges: the column, everything off
    page.goto(BASE + "/#admin/exchanges"); page.wait_for_selector("section:visible th:has-text('Websocket')", timeout=15000)
    rows = page.locator("section:visible tbody tr")
    assert rows.count() >= len(exchanges)
    for name in exchanges: assert "off" in page.locator("section:visible tbody tr", has_text=name).first.inner_text()
    # ---- Admin > Overview: master switch from the UI
    page.goto(BASE + "/#admin/general"); page.wait_for_selector("section:visible >> text=Live feeds", timeout=15000)
    page.click("button:has-text('Start feeds')"); page.wait_for_selector("button:has-text('Stop feeds')", timeout=15000)
    # ---- the exchange switches, in the UI
    page.goto(BASE + "/#admin/exchanges"); page.wait_for_selector("section:visible th:has-text('Websocket')")
    for name in exchanges: page.locator("section:visible tbody tr", has_text=name).first.locator("input[type=checkbox]").first.check()
    for name in exchanges: page.wait_for_function("n => [...document.querySelectorAll('section:not([hidden]) tbody tr')].some(r => r.innerText.includes(n) && /live|idle/.test(r.innerText))", arg=name, timeout=60000)
    # ---- Overview: the table
    page.goto(BASE + "/#admin/general"); page.wait_for_selector("section:visible >> text=Streaming"); page.wait_for_timeout(3000)
    text = page.locator("section:visible").first.inner_text()
    for name in exchanges: assert re.search(rf"{name}\s+(live|idle)", text), text
    # ---- dashboard: quotes move, ages stay small, no polling
    page.goto(BASE + "/#arbitrage/dashboard"); page.wait_for_selector("span.age", timeout=20000); n = len(page.requests)
    snap = lambda: [t.inner_text() for t in page.query_selector_all("section:not([hidden]) tbody tr td:nth-child(2)")]
    a = snap(); page.wait_for_timeout(5000); b = snap()
    ages = [t.inner_text() for t in page.query_selector_all("span.age")]
    assert a != b, f"prices change within 5 s: {a} -> {b}"
    assert all(x == "no data" or int(x[:-1]) <= 10 for x in ages), ages
    assert not [u for u in page.requests[n:] if "/api/dashboard" in u or u.endswith("/api/state")], "no polling"
    # ---- back to off through the UI
    page.goto(BASE + "/#admin/general"); page.wait_for_selector("section:visible >> text=Live feeds")
    page.click("button:has-text('Stop feeds')"); page.wait_for_selector("button:has-text('Start feeds')", timeout=15000)
