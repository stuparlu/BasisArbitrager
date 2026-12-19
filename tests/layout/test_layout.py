"""Alignment rules, checked on every page in a real browser instead of by eye:
  1. In every table the header of a column and ALL its cells share one edge (left edge for a left column, right edge for a right column, centre for a centred one),
     whatever sits in the cell (text, input, check box, badges, buttons).
  2. No page scrolls sideways: wide tables scroll inside their own wrapper.
A violation names the page, the table, the column and the distance in pixels."""
import pytest

VIEWS = ["arbitrage/dashboard", "arbitrage/opportunities", "arbitrage/opportunities/triangular", "arbitrage/history", "arbitrage/pairs", "arbitrage/live", "reports", "reports/1",
         "admin/general", "admin/users", "admin/exchanges", "admin/tokens", "admin/notifiers", "admin/accounts", "admin/settings", "admin/login"]
TOL = 3          # px
# 1680 and 1100 = the desktop widths he works at; 400 and 360 = the phone-ish widths where a grid track or a fixed
# min-width stops fitting (the opportunity cards' 440 px floor was reported there on 13 Dec).
WIDTHS = [1680, 1100, 400, 360]

CHECK = """(tol) => {
  const out = [];
  const BOX = 'input,select,textarea,button,svg,img,canvas,.badge,code';
  const leaves = el => {
    const rects = [];
    const walk = n => {
      if (n.nodeType === 3) { if (!n.textContent.trim()) return; const r = document.createRange(); r.selectNodeContents(n); for (const q of r.getClientRects()) if (q.width) rects.push(q); return; }
      if (n.nodeType !== 1) return;
      const cs = getComputedStyle(n); if (cs.display === 'none' || cs.visibility === 'hidden') return;
      if (n.matches(BOX)) { const q = n.getBoundingClientRect(); if (q.width) rects.push(q); return; }
      n.childNodes.forEach(walk);
    };
    walk(el); return rects;
  };
  const box = el => { const r = leaves(el); if (!r.length) return null; return {l: Math.min(...r.map(q => q.left)), r: Math.max(...r.map(q => q.right))}; };
  const edge = (b, a) => a === 'l' ? b.l : a === 'r' ? b.r : (b.l + b.r) / 2;
  const align = th => { const a = getComputedStyle(th).textAlign; return a === 'right' || a === 'end' ? 'r' : a === 'center' ? 'c' : 'l'; };
  const visible = el => !!(el.offsetParent || el.getClientRects().length) && !el.closest('[hidden]');
  [...document.querySelectorAll('table')].filter(visible).forEach((t, ti) => {
    const ths = [...t.querySelectorAll('thead th')]; if (!ths.length) return;
    const name = (t.className || 'table') + '#' + ti + ' [' + (t.closest('.card')?.querySelector('.card__title,h2,h3,.card__toggle')?.textContent.trim().slice(0, 30) ?? '') + ']';
    ths.forEach((th, i) => {
      const a = align(th), hb = box(th); const cells = [...t.querySelectorAll('tbody tr')].map(r => r.children[i]).filter(c => c && c.colSpan === 1 && visible(c));
      const bs = cells.map(box).filter(Boolean); if (!bs.length) return;
      const ref = hb ? edge(hb, a) : edge(bs[0], a);
      bs.forEach(b => { const d = Math.abs(edge(b, a) - ref); if (d > tol) out.push(name + ' column "' + th.textContent.trim() + '" (' + a + '-aligned): cell ' + d.toFixed(0) + 'px off the ' + (hb ? 'header' : 'first cell')); });
    });
  });
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push('page scrolls sideways: scrollWidth ' + document.documentElement.scrollWidth + ' > ' + innerWidth);
  return [...new Set(out)];
}"""


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("view", VIEWS)
def test_tables_are_aligned_and_pages_do_not_scroll_sideways(open_page, view, width):
    page, errors = open_page(width)
    page.evaluate("v => { location.hash = '#' + v; }", view); page.wait_for_timeout(700)
    bad = page.evaluate(CHECK, TOL)
    page.evaluate("document.querySelectorAll('.card__toggle[aria-expanded=false]').forEach(b => b.click())"); page.wait_for_timeout(200)       # tables inside folded cards count too
    bad += [b for b in page.evaluate(CHECK, TOL) if b not in bad]
    assert not errors, errors
    assert not bad, f"{view} at {width}px:\n  " + "\n  ".join(bad)
