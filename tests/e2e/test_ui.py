"""The UI in a real browser (headless Chromium in this image) against the running stack: no exchange-stream control is left in the admin pages, and a
dashboard that moves by push (no polling)."""
import time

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


def test_no_exchange_stream_controls(stack, page):
    """The feeds master switch, the per-exchange Websocket column and the websocket limits card are gone."""
    page.goto(BASE + "/#admin/exchanges"); page.wait_for_selector("section:visible th:has-text('Can do')", timeout=15000)
    assert page.locator("section:visible th:has-text('Websocket')").count() == 0, "the Websocket column is gone"
    assert page.locator("text=Websocket limits").count() == 0, "the websocket limits card is gone"
    page.goto(BASE + "/#admin/general"); page.wait_for_selector("section:visible >> text=Collector", timeout=15000)
    assert page.locator("text=Live feeds").count() == 0, "the Live feeds card is gone"
    assert page.locator("button:has-text('Start feeds')").count() == 0, "the feeds button is gone"


def test_dashboard_moves_by_push(stack, page):
    if not stack.get("watchlist"): pytest.skip("nothing on a watchlist: no quotes to show")
    stack.call("post", "collector", json={"collecting": True}); stack.call("patch", "settings", json={"values": {"collector.interval_s": 5}})
    page.goto(BASE + "/#arbitrage/dashboard"); page.wait_for_selector("span.age", timeout=20000); n = len(page.requests)
    snap = lambda: [t.inner_text() for t in page.query_selector_all("section:not([hidden]) tbody tr td:nth-child(2)")]
    a = snap(); page.wait_for_timeout(7000); b = snap()
    assert a != b, f"prices change within 7 s: {a} -> {b}"
    assert not [u for u in page.requests[n:] if "/api/dashboard" in u or u.endswith("/api/state")], "no polling: the socket pushes"
