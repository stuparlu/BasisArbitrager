"""Admin > Tokens: a token is looked up at ONE chosen DEX (never at another venue): the form names it and sends its exchange id with the chain."""
import json


def test_the_token_form_names_the_dex_that_looks_the_token_up(open_page):
    page, errors = open_page(width=1100); posted = []
    page.on("request", lambda r: posted.append(json.loads(r.post_data)) if r.method == "POST" and r.url.endswith("/api/tokens") else None)
    page.evaluate("location.hash = '#admin/tokens'"); page.wait_for_selector("label:has-text('Look up at')", timeout=10000)
    assert not page.locator("label:text-is('Chain')").count(), "the form still asks for a chain instead of a DEX"
    sel = page.locator("label:has-text('Look up at') select"); assert "Jupiter (Solana)" in sel.inner_text() and "Binance" not in sel.inner_text()      # DEXes only: the token chain comes from the venue
    sel.select_option(label="Jupiter (Solana)")
    page.get_by_placeholder("mint / contract address").fill("So11111111111111111111111111111111111111112")
    page.get_by_role("button", name="Add token").click(); page.wait_for_timeout(500)
    assert posted == [dict(chain="solana", exchange_id=3, address="So11111111111111111111111111111111111111112")], posted
    assert not errors, errors
