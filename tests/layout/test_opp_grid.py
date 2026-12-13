"""The opportunity cards of both subtabs must fit their grid (user bug, 13 Dec 2026: at a ~400 px window the Cross-Exchange
and Triangular cards stayed 440 px wide — the old `minmax(var(--opp-card-min), 1fr)` track FLOOR — so their right side was
cut off and the page scrolled sideways, while the plain cards above them sized to the container.

The track is `minmax(min(var(--opp-card-min), 100%), 1fr)`: one column while the content is narrower than the 440 px card
minimum, and as many equal tracks as fit above it. Real browser (tests image Chromium), API and socket stubbed, a dashboard
frame pushed so the cards exist."""

import json

import pytest

from .conftest import DASHBOARD, WS

CARD_MIN = 440          # --opp-card-min in css/literals.css
GAP = 16                # .opp-grid gap
TOL = 1                 # px

GRID = """() => {
  const vis = el => !!(el.offsetParent || el.getClientRects().length) && !el.closest('[hidden]');
  const main = document.querySelector('main');
  const cs = getComputedStyle(main), mr = main.getBoundingClientRect();
  const inner = (mr.right - parseFloat(cs.paddingRight)) - (mr.left + parseFloat(cs.paddingLeft));
  const grids = [...main.querySelectorAll('.opp-grid')].filter(vis).map(g => {
    const gr = g.getBoundingClientRect();
    const cards = [...g.children].filter(vis).map(el => {
      const r = el.getBoundingClientRect();
      const inner_ = [...el.querySelectorAll('*')].map(n => n.getBoundingClientRect().right).filter(x => x);
      return {w: +r.width.toFixed(1), right: +r.right.toFixed(1), left: +r.left.toFixed(1),
              contentRight: inner_.length ? +Math.max(...inner_).toFixed(1) : +r.right.toFixed(1)};
    });
    return {width: +gr.width.toFixed(1), right: +gr.right.toFixed(1), left: +gr.left.toFixed(1),
            tracks: getComputedStyle(g).gridTemplateColumns.split(' ').filter(Boolean).length, cards};
  });
  return {inner: +inner.toFixed(1), grids,
          scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth};
}"""


@pytest.mark.parametrize("width", [360, 400, 480, 900, 1680])
@pytest.mark.parametrize("view", ["arbitrage/opportunities", "arbitrage/opportunities/triangular"])
def test_opportunity_cards_fit_their_grid(open_page, view, width):
    page, errors = open_page(width=width, height=868)
    page.evaluate("v => { location.hash = '#' + v; }", view)
    page.wait_for_timeout(600)
    WS[-1].send(json.dumps(DASHBOARD))
    page.wait_for_timeout(800)
    r = page.evaluate(GRID)

    assert r["grids"], f"{view} at {width}px: no visible .opp-grid"
    assert r["scroll"] <= r["client"] + TOL, f"{view} at {width}px: page scrolls sideways ({r['scroll']} > {r['client']})"

    tracks_wanted = max(1, int((r["inner"] + GAP) // (CARD_MIN + GAP)))
    for g in r["grids"]:
        assert abs(g["width"] - r["inner"]) <= TOL, f"{view} at {width}px: grid {g['width']}px inside {r['inner']}px of content"
        assert g["tracks"] == tracks_wanted, f"{view} at {width}px: {g['tracks']} grid tracks for {r['inner']}px of content (want {tracks_wanted})"
        track = (g["width"] - (g["tracks"] - 1) * GAP) / g["tracks"]
        for c in g["cards"]:
            assert abs(c["w"] - track) <= TOL, f"{view} at {width}px: card {c['w']}px wide, its track is {track:.1f}px"
            assert c["right"] <= g["right"] + TOL, f"{view} at {width}px: card ends at {c['right']}px, the grid at {g['right']}px"
            assert c["contentRight"] <= c["right"] + TOL, f"{view} at {width}px: card content runs to {c['contentRight']}px, the card ends at {c['right']}px"
    assert not errors, errors
