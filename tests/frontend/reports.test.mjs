/* Reports page in jsdom: the saved list, a report detail with BOTH cross-exchange pairs and triangles, and an expanded
 * triangle showing its routes and availability windows. Data is a stubbed fetch, no server. */
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><body></body>', {url: 'http://app.test/', pretendToBeVisual: true});
const g = globalThis;
for (const k of ['window', 'document', 'location', 'HTMLElement', 'Node', 'HTMLCanvasElement']) if (dom.window[k]) Object.defineProperty(g, k, {value: dom.window[k], configurable: true, writable: true});
Object.defineProperty(g, 'navigator', {value: dom.window.navigator, configurable: true});
g.requestAnimationFrame = f => setTimeout(f, 0);

let bad = 0;
const ok = (c, m) => { console.log((c ? 'ok   ' : 'FAIL ') + m); if (!c) bad = 1; };
const wait = ms => new Promise(r => setTimeout(r, ms));
const NOW = Date.now();
const LIST = [{id: 1, user_id: 1, name: 'week', created_at: NOW, period_from: NOW - 86400000, period_to: NOW, pairs_checked: 1, pairs_found: 1, triangles_checked: 2, triangles_found: 1, samples: 55}];
const DETAIL = {...LIST[0],
  pairs: [dict_pair()],
  triangles: [dict_tri()]};

function dict_pair() {
  return {id: 1, pair_id: 1, pair: 'BTC/USDT', min_net_bps: 12.5, samples: 55, hits: 12, max_net_bps: 80.0, avg_net_bps: 34.17,
    first_seen: NOW - 360000, last_seen: NOW - 100000, available_s: 120.0, longest_s: 50.0, windows: 5, best_route: 'buy bybit spot → sell binance spot',
    routes: [{buy_label: 'bybit spot', sell_label: 'binance spot', buy_fee_bps: 10.0, sell_fee_bps: 10.0, hits: 12, max_net_bps: 80.0, avg_net_bps: 34.17,
      first_seen: NOW - 360000, last_seen: NOW - 100000, available_s: 120.0, longest_s: 50.0}],
    window_list: [{start_ts: NOW - 300000, end_ts: NOW - 250000, duration_s: 50.0, max_net_bps: 30.0, best_route: 'buy bybit spot → sell binance spot'}]};
}
function dict_tri() {
  return {id: 1, opportunity_id: 1, exchange: 'bybit', legs: ['BTCUSDT', 'ETHBTC', 'ETHUSDT'], min_net_bps: 50.0, samples: 8, hits: 4,
    max_net_bps: 967.03, avg_net_bps: 967.03, first_seen: NOW - 60000, last_seen: NOW, available_s: 40.0, longest_s: 30.0, windows: 2,
    best_route: 'USDT → BTC → ETH → USDT',
    routes: [{path: 'USDT → BTC → ETH → USDT', legs: [{label: 'BTCUSDT', side: 'buy', fee_bps: 10.0}, {label: 'ETHBTC', side: 'buy', fee_bps: 10.0}, {label: 'ETHUSDT', side: 'sell', fee_bps: 10.0}],
      hits: 4, max_net_bps: 967.03, avg_net_bps: 967.03, first_seen: NOW - 60000, last_seen: NOW, available_s: 40.0, longest_s: 30.0}],
    window_list: [{start_ts: NOW - 60000, end_ts: NOW - 30000, duration_s: 30.0, max_net_bps: 967.03, best_route: 'USDT → BTC → ETH → USDT'},
      {start_ts: NOW - 10000, end_ts: NOW, duration_s: 10.0, max_net_bps: 967.03, best_route: 'USDT → BTC → ETH → USDT'}]};
}

const j = x => ({ok: true, status: 200, json: async () => x});
g.fetch = async url => {
  const u = String(url);
  if (u.includes('/api/reports/1')) return j(DETAIL);
  if (u.includes('/api/reports')) return j(LIST);
  return j([]);
};

const { session } = await import('../../frontend/js/core/state/session.js');
const { settings } = await import('../../frontend/js/core/state/settings.js');
const { ReportsPage } = await import('../../frontend/js/pages/reports/index.js');
session.setMe({id: 1, username: 'admin', is_admin: true});
await settings.load();
const page = new ReportsPage(); document.body.append(page.el);
page.show('');
await wait(30);
ok(page.el.textContent.includes('week') && page.el.textContent.includes('Triangles found') && page.el.textContent.includes('1 / 2'), 'saved list shows the report, the triangles column and its found/checked ratio');

page.show('1');
await wait(30);
const text = page.el.textContent;
ok(text.includes('BTCUSDT') && text.includes('ETHBTC') && text.includes('ETHUSDT'), 'the report detail lists the triangle legs');
ok(text.includes('USDT → BTC → ETH → USDT'), 'the best direction path is shown');
const details = [...page.el.querySelectorAll('button')].filter(b => b.textContent === 'Details');
ok(details.length === 2, 'one Details button for the pair and one for the triangle: ' + details.length);
details[details.length - 1].click();
await wait(30);
const expanded = page.el.textContent;
ok(expanded.includes('Buy') && expanded.includes('Sell') && expanded.includes('10.0 bps'), 'the expanded triangle lists each leg with side and fee');
ok(page.el.querySelectorAll('table').length >= 4, 'pairs, triangles, routes and windows tables rendered: ' + page.el.querySelectorAll('table').length);
process.exit(bad);
