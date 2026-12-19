"""The UI in a real browser (headless Chromium in this image) against the running stack: no exchange-stream control is left in the admin pages, a
dashboard that moves by push (no polling), and the notifier screens (Admin > Notifiers, the user's Notifications card)."""
import time
import uuid

import pytest

playwright = pytest.importorskip("playwright.sync_api")
from conftest import BASE
from mail_catcher import MailCatcher, host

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


def field(view, label):
    """The field whose caption is `label` in the visible admin view. A <select> inside its <label> takes the option texts into
    the label's textContent ("ServicePickEmail"), so get_by_label(exact) only matches inputs; match the caption span instead."""
    return view.locator(f'label.field:has(> span:text-is("{label}"))')


def test_notifiers_admin_and_account_ui(stack, page):
    """Admin > Notifiers: add a notifier built from the email descriptor (no recipient field), give the stack user one address on
    the Account page, then delete the notifier and read the confirmation dialog — the placeholder bug of task 08/13, live."""
    name = "e2e-ui-" + uuid.uuid4().hex[:8]
    nid = None
    view = lambda: page.locator("main section:visible").first        # the visible admin view: its hidden siblings hold their own fields
    with MailCatcher() as mail:
        try:
            page.goto(BASE + "/#admin/notifiers")
            service = field(view(), "Service").locator("select"); service.wait_for(timeout=15000)
            service.select_option("email")
            for label in ("Host", "Port", "Security", "Username", "Password", "From"):
                field(view(), label).wait_for(timeout=10000)
            assert field(view(), "To").count() == 0 and field(view(), "Recipient").count() == 0, "the transport has no recipient field"
            field(view(), "Name").locator("input").fill(name)
            field(view(), "Host").locator("input").fill(host())
            field(view(), "Port").locator("input").fill(str(mail.port))
            field(view(), "Security").locator("select").select_option("none")
            field(view(), "From").locator("input").fill("e2e@example.test")
            view().get_by_role("button", name="Add notifier").click()
            page.wait_for_selector(f"main section:visible tbody tr:has-text('{name}')", timeout=10000)
            row = page.locator("main section:visible tbody tr", has_text=name).first
            assert "Email" in row.inner_text(), f"the row shows the service: {row.inner_text()}"
            nid = next(n["id"] for n in stack.get("notifiers") if n["name"] == name)

            page.goto(BASE + "/#admin/login")
            notifier_select = field(view(), "Notifier").locator("select"); notifier_select.wait_for(timeout=15000)
            notifier_select.select_option(str(nid))
            field(view(), "Address").locator("input").fill("ui@example.test")
            view().get_by_role("button", name="Add address").click()
            page.wait_for_selector("main section:visible tbody tr:has-text('ui@example.test')", timeout=10000)
            entry_row = page.locator("main section:visible tbody tr", has_text="ui@example.test").first
            assert name.lower() in entry_row.inner_text().lower(), f"the entry shows its notifier: {entry_row.inner_text()}"

            page.goto(BASE + "/#admin/notifiers")
            page.wait_for_selector(f"main section:visible tbody tr:has-text('{name}') td:nth-child(4):has-text('1')", timeout=15000)
            page.locator("main section:visible tbody tr", has_text=name).first.get_by_role("button", name="Delete").click()
            page.wait_for_selector(".modal--dialog .modal__msg", timeout=5000)
            text = page.locator(".modal--dialog .modal__msg").first.inner_text()
            assert name in text and "1" in text and "{" not in text, f"the confirmation dialog names the notifier and its users: {text}"
            page.locator(".modal--dialog").get_by_role("button", name="Delete notifier").click()
            page.wait_for_function("n => ![...document.querySelectorAll('tbody tr')].some(r => r.textContent.includes(n))", arg=name, timeout=10000)
            nid = None

            page.goto(BASE + "/#admin/login")
            page.wait_for_selector("section:visible >> text=no addresses yet", timeout=15000)
            assert page.locator("main section:visible td", has_text="ui@example.test").count() == 0, "the entry went with the notifier"
        finally:
            if nid is not None: stack.call("delete", f"notifiers/{nid}")
