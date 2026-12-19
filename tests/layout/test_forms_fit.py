"""Form rows stay inside their cards and no page scrolls sideways once the forms are POPULATED the way the user fills them
(a market row added, a pair picked, an exchange chosen, a credential row added). The default-state guard of test_layout.py
never saw the form overflow because every form renders empty there; this is the acceptance proof of the CSS fix (form rows
wrap, a select may shrink, flex children get min-width:0) and the regression barrier for every future form."""
import pytest

# every visible element of main must end inside its card's content box (or main's, outside a card); tables scroll in their own wrapper
CHECK = """() => {
  const vis = el => !!(el.offsetParent || el.getClientRects().length) && !el.closest('[hidden]');
  const skip = el => !!el.closest('.table-wrap, .scroll-x');
  const fixed = el => ['absolute', 'fixed'].includes(getComputedStyle(el).position);
  const main = document.querySelector('main');
  const cs = getComputedStyle(main), mr = main.getBoundingClientRect();
  const mainRight = mr.right - parseFloat(cs.paddingRight);
  const bad = [];
  for (const el of main.querySelectorAll('*')) {
    if (!vis(el) || skip(el) || fixed(el)) continue;
    const card = el.parentElement ? el.parentElement.closest('.card') : null;   // the element's OWN card (a card is checked against main)
    const lim = card ? card.getBoundingClientRect().right - parseFloat(getComputedStyle(card).paddingRight) : mainRight;
    const r = el.getBoundingClientRect();
    if (r.right > lim + 1) bad.push((el.tagName + '.' + el.className).slice(0, 60) + ' ends ' + Math.round(r.right - lim) + 'px past its card');
  }
  return {bad: [...new Set(bad)].slice(0, 10), scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth};
}"""

HELPERS = """
  const ROOT = h1 => [...document.querySelectorAll('main section')].find(s => s.querySelector('h1')?.textContent.trim().startsWith(h1));
  const visible = el => !!el && !el.closest('[hidden]') && !!(el.offsetParent || el.getClientRects().length);
  const fieldOf = (root, label) => [...root.querySelectorAll('label.field')].filter(visible).find(f => f.querySelector('span')?.textContent.trim().startsWith(label));
  const buttonOf = (root, text) => [...root.querySelectorAll('button')].filter(visible).find(b => b.textContent.trim() === text);
"""

WIDTHS = [360, 400, 1680]


def go(page, view):
    page.evaluate("v => { location.hash = '#' + v; }", view)
    page.wait_for_timeout(700)


def pick(page, h1, label, value):
    page.evaluate("([h1, label, value]) => {" + HELPERS + """
      const s = fieldOf(ROOT(h1), label).querySelector('select'); s.value = String(value); s.dispatchEvent(new Event('change', {bubbles: true}));
    }""", [h1, label, value])


def press(page, h1, text):
    page.evaluate("([h1, text]) => {" + HELPERS + " buttonOf(ROOT(h1), text).click(); }", [h1, text])


def check(page, where):
    r = page.evaluate(CHECK)
    assert r["bad"] == [], f"{where}: " + "; ".join(r["bad"])
    assert r["scroll"] <= r["client"] + 1, f"{where}: the page scrolls sideways ({r['scroll']} > {r['client']})"


@pytest.mark.parametrize("width", WIDTHS)
def test_populated_forms_stay_inside_their_cards(open_page, width):
    page, errors = open_page(width)

    # ---- Pairs & markets: a market row added (binance spot), switched to a DEX market (jupiter tokens), then the markets card's add-market row
    go(page, "arbitrage/pairs")
    page.get_by_role("button", name="+ market").click()
    check(page, f"pairs add-pair market row at {width}")
    pick(page, "Pairs & markets", "Exchange", "1"); pick(page, "Pairs & markets", "Type", "spot")
    check(page, f"pairs spot market row at {width}")
    pick(page, "Pairs & markets", "Type", "dex"); pick(page, "Pairs & markets", "Exchange", "3")
    check(page, f"pairs dex market row at {width}")
    press(page, "Pairs & markets", "Markets")
    page.wait_for_timeout(200)
    check(page, f"pairs markets card add-market row at {width}")

    # ---- Opportunities: the unwatched pair picked fills the Exchanges check group
    go(page, "arbitrage/opportunities")
    pick(page, "Opportunities", "Pair", "3")
    check(page, f"opportunities add form with the pair picked at {width}")

    # ---- Opportunities > Triangular: an exchange chosen fills the three leg selects
    go(page, "arbitrage/opportunities/triangular")
    pick(page, "Opportunities", "Exchange", "1")
    check(page, f"triangular add form with the exchange picked at {width}")

    # ---- Admin > Accounts: a credential row added
    go(page, "admin/accounts")
    press(page, "Accounts & credentials", "Set credentials")
    page.wait_for_timeout(200)
    press(page, "Accounts & credentials", "+ key")
    page.wait_for_timeout(200)
    check(page, f"accounts credential row at {width}")

    # ---- every other form at its default state (settings cards unfolded first; the notifier service chosen so its field row shows)
    for view in ("admin/settings", "admin/users", "admin/exchanges", "admin/tokens", "admin/notifiers", "admin/login", "reports"):
        go(page, view)
        page.evaluate("document.querySelectorAll('.card__toggle[aria-expanded=false]').forEach(b => b.click())")
        check(page, f"{view} at {width}")
    go(page, "admin/notifiers")
    pick(page, "Notifiers", "Service", "email")
    page.wait_for_timeout(200)
    check(page, f"admin/notifiers with the service chosen at {width}")

    assert not errors, errors
