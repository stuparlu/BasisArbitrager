"""Layout checks in a real browser (headless Chromium of the tests image) against the frontend files, with every /api call and the live websocket stubbed:
no stack, no database, nothing on the host. The page is the real UI; only the data is canned."""
import functools, http.server, json, pathlib, re, socketserver, sys, threading, time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]          # app/ (in the tests image: /app)
sys.path.insert(0, str(ROOT))
FRONTEND = ROOT / "frontend"
NOW = int(time.time() * 1000)

from backend.entity import SETTINGS                          # noqa: E402  (the real registry: every setting row the Settings page really shows)


def _settings():
    return [dict(key=s.key, group=s.group, label=s.label, help=s.help, type=s.type, unit=s.unit, min=s.min, max=s.max,
                 default=s.public(s.default), value=s.public(s.default), is_default=True) for s in SETTINGS]


ME = dict(id=1, username="admin", email=None, is_admin=True, is_active=True, must_change_password=False, has_password=True, created_at=NOW, last_login_at=NOW, accounts_count=1, watchlist_count=2)
USERS = [ME, dict(ME, id=2, username="bob", email="bob@example.com", is_admin=False, accounts_count=0, watchlist_count=0)]
EXCHANGES = [
    dict(id=1, name="binance", kind="cex", api_base="https://api.binance.com", enabled=True, created_at=NOW, accounts_count=0, markets_count=2, fetcher=True, capabilities=["bulk_book"]),
    dict(id=2, name="bybit", kind="cex", api_base="https://api.bybit.com", enabled=True, created_at=NOW, accounts_count=1, markets_count=2, fetcher=True, capabilities=["bulk_book"]),
    dict(id=3, name="jupiter", kind="dex", api_base="https://lite-api.jup.ag", chain="solana", enabled=True, created_at=NOW, accounts_count=0, markets_count=1, fetcher=True, capabilities=["swap_quote"])]
MARKETS = [dict(id=i, pair_id=1, exchange_id=e["id"], exchange=e["name"], kind=e["kind"], api_base=e["api_base"], market_type="spot", market_symbol="BTCUSDT", symbol_label="BTCUSDT", base_token_id=None, quote_token_id=None, fee_taker_bps=10.0, enabled=True) for i, e in enumerate(EXCHANGES[:2], 1)]
PAIRS = [dict(id=1, base_symbol="BTC", quote_symbol="USDT", supported_exchanges=[1, 2], created_at=NOW, name="BTC/USDT", markets=MARKETS, watchers=1),
         dict(id=2, base_symbol="ETH", quote_symbol="BTC", supported_exchanges=[1, 2], created_at=NOW, name="ETH/BTC", markets=[], watchers=0),
         dict(id=3, base_symbol="SOL", quote_symbol="USDT", supported_exchanges=[1, 2], created_at=NOW, name="SOL/USDT", watchers=0,
              markets=[dict(id=4, pair_id=3, exchange_id=1, exchange="binance", kind="cex", api_base="https://api.binance.com", market_type="spot", market_symbol="SOLUSDT", symbol_label="SOLUSDT", base_token_id=None, quote_token_id=None, fee_taker_bps=10.0, enabled=True),
                       dict(id=5, pair_id=3, exchange_id=2, exchange="bybit", kind="cex", api_base="https://api.bybit.com", market_type="spot", market_symbol="SOLUSDT", symbol_label="SOLUSDT", base_token_id=None, quote_token_id=None, fee_taker_bps=10.0, enabled=True)])]
WATCH = [dict(id=1, user_id=1, pair_id=1, exchange_ids=[1, 2], min_gap_bps=0.0, enabled=True, created_at=NOW, pair="BTC/USDT"),
         dict(id=2, user_id=1, pair_id=2, exchange_ids=[1, 2], min_gap_bps=12.5, enabled=False, created_at=NOW, pair="ETH/BTC")]
ACCOUNTS = [dict(id=1, user_id=1, exchange_id=2, label="main", is_demo=True, enabled=True, user="admin", exchange="bybit", credential_keys=["api_key", "api_secret"])]
STATE = dict(collecting=True, interval_s=10, history_days=7, runs=12, last_run_ms=NOW, took_s=1.2, errors={}, markets=3, queued=2, deferred=0, overruns=0, now=NOW,
             scheduler=dict(markets=3, rest=3, oldest_age_s=4.5, never_fetched=0, due=2, queued=2, deferred=0, venues={"bybit": dict(used=2, left=198), "jupiter": dict(used=3, left=0)}))
MARKET_ROWS = [dict(id=1, label="binance spot", exchange="binance", market_type="spot", market_symbol="BTCUSDT", fee_taker_bps=10.0, bid=100.0, ask=101.0, price=100.5, bid_depth=1.25, ask_depth=0.5, fetched_at=NOW - 3000, stale=False, route=None, impact_bps=None, gas_bps=0.0, max_age_s=30),
               dict(id=2, label="bybit spot", exchange="bybit", market_type="spot", market_symbol="BTCUSDT", fee_taker_bps=10.0, bid=103.0, ask=104.0, price=103.5, bid_depth=2.0, ask_depth=1.0, fetched_at=NOW - 120000, stale=True, route=None, impact_bps=None, gas_bps=0.0, max_age_s=30),
               dict(id=3, label="jupiter dex", exchange="jupiter", market_type="dex", market_symbol=None, fee_taker_bps=0.0, bid=102.0, ask=102.5, price=102.25, bid_depth=None, ask_depth=None, fetched_at=NOW - 8000, stale=False, route="jupiterz rfq / metis onchain", impact_bps=12.34, gas_bps=2.0, max_age_s=60)]
DASHBOARD = dict(op="dashboard", user_id=1, now=NOW, state=STATE, watches=[dict(WATCH[0], markets=MARKET_ROWS, routes=[dict(buy="binance spot", sell="bybit spot", gross_bps=29.7, net_bps=9.7, coins=0.5, alert=True)], best=None)], cycles=[dict(path="WBTC → USDC (jupiter) → WBTC (raydium)", start="WBTC", legs=2, gross_bps=31.2, net_bps=11.2, size=0.5, age_s=3), dict(path="SOL → USDC (raydium) → WETH (jupiter) → SOL (raydium)", start="SOL", legs=3, gross_bps=-4.0, net_bps=-34.0, size=None, age_s=None)])
TOKENS = [dict(id=1, chain="solana", address="3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh", symbol="WBTC", decimals=8, enabled=True, created_at=NOW, markets_count=0),
          dict(id=2, chain="solana", address="Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", symbol="USDT", decimals=6, enabled=True, created_at=NOW, markets_count=1)]
REPORTS = [dict(id=1, user_id=1, name="week", created_at=NOW, period_from=NOW - 10080 * 60000, period_to=NOW, pairs_checked=1, pairs_found=1, triangles_checked=2, triangles_found=1, samples=55)]
REPORT_DETAIL = dict(REPORTS[0],
    pairs=[dict(id=1, pair_id=1, pair="BTC/USDT", min_net_bps=12.5, samples=55, hits=12, max_net_bps=80.0, avg_net_bps=34.17,
                first_seen=NOW - 360000, last_seen=NOW - 100000, available_s=120.0, longest_s=50.0, windows=5, best_route="buy bybit spot → sell binance spot",
                routes=[dict(buy_label="bybit spot", sell_label="binance spot", buy_fee_bps=10.0, sell_fee_bps=10.0, hits=12, max_net_bps=80.0, avg_net_bps=34.17,
                             first_seen=NOW - 360000, last_seen=NOW - 100000, available_s=120.0, longest_s=50.0)],
                window_list=[dict(start_ts=NOW - 300000, end_ts=NOW - 250000, duration_s=50.0, max_net_bps=30.0, best_route="buy bybit spot → sell binance spot")])],
    triangles=[dict(id=1, opportunity_id=1, exchange="bybit", legs=["BTCUSDT", "ETHBTC", "ETHUSDT"], min_net_bps=50.0, samples=8, hits=4,
                    max_net_bps=967.03, avg_net_bps=967.03, first_seen=NOW - 60000, last_seen=NOW, available_s=40.0, longest_s=30.0, windows=2,
                    best_route="USDT → BTC → ETH → USDT",
                    routes=[dict(path="USDT → BTC → ETH → USDT", legs=[dict(label="BTCUSDT", side="buy", fee_bps=10.0), dict(label="ETHBTC", side="buy", fee_bps=10.0), dict(label="ETHUSDT", side="sell", fee_bps=10.0)],
                                 hits=4, max_net_bps=967.03, avg_net_bps=967.03, first_seen=NOW - 60000, last_seen=NOW, available_s=40.0, longest_s=30.0)],
                    window_list=[dict(start_ts=NOW - 60000, end_ts=NOW - 30000, duration_s=30.0, max_net_bps=967.03, best_route="USDT → BTC → ETH → USDT"),
                                 dict(start_ts=NOW - 10000, end_ts=NOW, duration_s=10.0, max_net_bps=967.03, best_route="USDT → BTC → ETH → USDT")])])

TRI_MARKETS = [dict(id=11, label="BTCUSDT", market_symbol="BTCUSDT", pair="BTC/USDT", market_type="spot", exchange="bybit", addresses="",
                    bid=99999.5, ask=100000.5, price=100000.0, bid_depth=1.0, ask_depth=1.2, fee_taker_bps=10.0, gas_bps=0.0, max_age_s=30, fetched_at=NOW - 2000),
               dict(id=12, label="ETHBTC", market_symbol="ETHBTC", pair="ETH/BTC", market_type="spot", exchange="bybit", addresses="",
                    bid=0.0299, ask=0.03, price=0.02995, bid_depth=2.0, ask_depth=2.5, fee_taker_bps=10.0, gas_bps=0.0, max_age_s=30, fetched_at=NOW - 2000),
               dict(id=13, label="ETHUSDT", market_symbol="ETHUSDT", pair="ETH/USDT", market_type="spot", exchange="bybit", addresses="",
                    bid=3003.1, ask=3003.2, price=3003.15, bid_depth=3.0, ask_depth=3.5, fee_taker_bps=10.0, gas_bps=0.0, max_age_s=30, fetched_at=NOW - 2000)]
TRIANGLES = dict(watches=[dict(id=1, user_id=1, exchange_id=1, exchange="bybit", start_asset="USDT", min_net_bps=5.0, enabled=True, markets=TRI_MARKETS,
                               result=dict(error=None, ts=NOW, markets=3, triangles=2, checked=2, stale=0, hit_count=1, best=dict(path="USDT → BTC → ETH → USDT", net_bps=12.34),
                                           hits=[dict(path="USDT → BTC → ETH → USDT", key="1|2|3", net_bps=12.3456, gross_bps=42.5, size=1234.5678, profit=1.5242, start="USDT", age_s=0.5, lasted_s=7,
                                                      legs=[dict(market="BTCUSDT", side="buy", price=100000.5, size=1.0), dict(market="ETHBTC", side="buy", price=0.03, size=2.0), dict(market="ETHUSDT", side="sell", price=3003.1, size=3.0)])],
                                           directions=[dict(path="USDT → BTC → ETH → USDT", key="1|2|3", net_bps=12.3456, gross_bps=42.5, size=1234.5678, profit=1.5242, start="USDT", age_s=0.5, lasted_s=7, hit=True,
                                                      legs=[dict(market="BTCUSDT", side="buy", price=100000.5, size=1.0), dict(market="ETHBTC", side="buy", price=0.03, size=2.0), dict(market="ETHUSDT", side="sell", price=3003.1, size=3.0)]),
                                                      dict(path="USDT → ETH → BTC → USDT", key="3|2|1", net_bps=-78.5, gross_bps=-48.5, size=1234.5678, profit=-9.69, start="USDT", age_s=0.5, lasted_s=7, hit=False,
                                                      legs=[dict(market="ETHUSDT", side="buy", price=3003.2, size=3.0), dict(market="ETHBTC", side="sell", price=0.0299, size=2.0), dict(market="BTCUSDT", side="sell", price=99999.5, size=1.0)])])),
                          dict(id=2, user_id=1, exchange_id=1, exchange="bybit", start_asset=None, min_net_bps=0.0, enabled=False, result=None)])
TRI_WATCHES = [dict(w, result=None) for w in TRIANGLES["watches"]]
DASHBOARD["triangles"] = TRIANGLES
# The Triangular History subtab renders the shared chart panel: the same series shape as /api/history, plus its own tables.
TRI_HISTORY = dict(watch=TRI_WATCHES[0], markets=3, samples=2,
                   triangles=[dict(path="USDT → BTC → ETH → USDT", key="1|2|3", legs=["BTCUSDT", "ETHBTC", "ETHUSDT"], samples=2, hits=1,
                                   max_net_bps=12.35, avg_net_bps=4.0, first_seen=NOW - 60000, last_seen=NOW, available_s=20.0, longest_s=10.0,
                                   windows=[dict(start_ts=NOW - 40000, end_ts=NOW, max_net_bps=12.35, duration_s=20.0)])],
                   ts=[NOW - 60000, NOW], prices={"BTCUSDT": [100000.5, 100001.5], "ETHBTC": [0.03, 0.0301], "ETHUSDT": [3003.1, 3003.2]},
                   routes={"USDT → BTC → ETH → USDT": [11.0, 12.35], "USDT → ETH → BTC → USDT": [-77.0, -78.5]}, best=[11.0, 12.35], min_gap_bps=5.0,
                   stats=dict(points=2, raw_points=2, from_ts=NOW - 60000, to_ts=NOW, max_net=12.35, min_net=11.0, pct_above=100.0),
                   bounds=dict(first_ts=NOW - 60000, last_ts=NOW), window=dict(from_ts=NOW - 3600000, to_ts=NOW))
ROUTES = {"auth/me": ME, "users": USERS, "exchanges": EXCHANGES, "tokens": TOKENS, "pairs": PAIRS, "watchlist": WATCH, "accounts": ACCOUNTS, "reports": REPORTS, "reports/1": REPORT_DETAIL,
          "state": STATE, "info": dict(version="test"), "settings": _settings(),
          "database": dict(engine="postgres", size_bytes=1048576, rows={"quote_history": 10, "users": 2}, connections=dict(limit=20, used=1)),
          "notifiers": [dict(id=1, name="Admin mailbox", service="email", enabled=True, created_at=NOW, users_count=1, secrets_set=["password"],
                             config={"host": "smtp.example.com", "port": "587", "security": "starttls", "username": "mailer", "from": "bot@example.com"})],
          "notifiers/services": [dict(service="email", fields=["host", "port", "security", "username", "password", "from"], secrets=["password"],
                                      choices={"security": ["none", "starttls", "ssl"]}, required=["host", "from"])],
          "notifiers/mine": dict(notifiers=[dict(id=1, name="Admin mailbox", service="email")], entries=[dict(id=7, notifier_id=1, address="me@example.com")]),
          "dashboard": DASHBOARD, "triangular": TRI_WATCHES, "triangular/exchanges": [dict(id=1, name="bybit"), dict(id=2, name="binance")]}


def api_stub(route):
    path = route.request.url.split("/api/", 1)[1].split("?", 1)[0].rstrip("/")
    body = ROUTES.get(path)
    if path.endswith("/history") and path.startswith("markets/"): body = dict(ts=[NOW - 60000, NOW], mid=[100.0, 101.0], raw_points=2)
    if path == "history": body = dict(ts=[NOW - 60000, NOW], prices={"binance spot": [100.0, 101.0]}, routes={"r": [1.0, 2.0]}, bounds=dict(first_ts=NOW - 60000, last_ts=NOW), stats=dict(raw_points=2, points=2), min_gap_bps=1)
    if path.startswith("triangular/") and path.endswith("/history"): body = TRI_HISTORY
    if path.endswith("/book") and path.startswith("markets/"): body = dict(kind="orderbook", ts=NOW, cached=False, bids=[[100.0, 1.0]], asks=[[101.0, 1.0]], market=dict(pair="BTC/USDT", exchange="binance", market_type="spot", market_symbol="BTCUSDT"), summary=dict(bid=100.0, ask=101.0, mid=100.5, spread_bps=99.0))
    if body is None: body = [] if route.request.method == "GET" else {}
    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


WS = []          # every stubbed socket, newest last: a test pushes a frame with WS[-1].send(json.dumps(...))


def ws_stub(ws):
    WS.append(ws)
    ws.send(json.dumps({"op": "ready"}))
    def on(msg):
        m = json.loads(msg)
        if m.get("op") == "sub" and m.get("topic") == "dashboard": ws.send(json.dumps(DASHBOARD))
        if m.get("op") == "sub" and m.get("topic") == "state": ws.send(json.dumps(dict(op="state", **STATE)))
    ws.on_message(on)


@pytest.fixture(scope="session")
def site():
    h = functools.partial(_Handler, directory=str(FRONTEND))
    srv = socketserver.TCPServer(("127.0.0.1", 0), h); threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


class _Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        path = path.split("?", 1)[0]
        if path == "/": path = "/index.html"
        return super().translate_path(path[len("/static"):] if path.startswith("/static/") else path)
    def log_message(self, *a): pass


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
        yield b
        b.close()


@pytest.fixture
def open_page(browser, site):
    pages = []
    def go(width=1680, height=900):
        ctx = browser.new_context(viewport={"width": width, "height": height}); pages.append(ctx)
        page = ctx.new_page(); errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route(re.compile(r"^http://127\.0\.0\.1:\d+/api/"), api_stub); page.route_web_socket(re.compile(r"^ws://127\.0\.0\.1:\d+/api/ws"), ws_stub)   # NOT a glob: /static/js/api/index.js must stay a file
        page.goto(site + "/"); page.wait_for_selector("main", timeout=10000)
        return page, errors
    yield go
    for c in pages: c.close()
