"""The market form of Pairs & markets: a dex market names two TOKENS (on the chain of the chosen exchange), any other market a symbol."""
ROOT = "const root = [...document.querySelectorAll('main section')].find(s => s.querySelector('h1')?.textContent === 'Pairs & markets');"
PICK = """([label, value]) => { """ + ROOT + """ const f = [...root.querySelectorAll('.field')].find(x => x.textContent.trim().startsWith(label)); const s = f.querySelector('select'); s.value = value; s.dispatchEvent(new Event('change', {bubbles: true})); }"""
STATE = """() => { """ + ROOT + """ const f = t => [...root.querySelectorAll('.field')].find(x => x.textContent.trim().startsWith(t)); const vis = el => !!el && !el.hidden && !el.closest('[hidden]');
  const opts = t => [...f(t).querySelectorAll('option')].map(o => o.textContent);
  return {symbol: vis(f('Market symbol')), base: vis(f('Base token')), quote: vis(f('Quote token')), baseOpts: opts('Base token')}; }"""


def test_token_pickers_appear_for_a_dex_market_and_follow_the_exchanges_chain(open_page):
    page, errors = open_page(width=1400)
    page.evaluate("location.hash = '#arbitrage/pairs'"); page.get_by_role("button", name="+ market").wait_for(timeout=10000); page.get_by_role("button", name="+ market").click()
    s = page.evaluate(STATE); assert (s["symbol"], s["base"], s["quote"]) == (True, False, False)                       # spot: a venue symbol
    page.evaluate(PICK, ["Type", "dex"]); page.evaluate(PICK, ["Exchange", "3"])                                         # jupiter, chain solana
    s = page.evaluate(STATE); assert (s["symbol"], s["base"], s["quote"]) == (False, True, True) and len(s["baseOpts"]) == 3 and any("WBTC" in o for o in s["baseOpts"]), s     # placeholder + the two tokens
    page.evaluate(PICK, ["Exchange", "1"]); s = page.evaluate(STATE); assert s["baseOpts"] == ["— choose —"]             # binance has no chain: no tokens offered
    page.evaluate(PICK, ["Type", "spot"]); s = page.evaluate(STATE); assert (s["symbol"], s["base"], s["quote"]) == (True, False, False)
    assert not errors, errors
