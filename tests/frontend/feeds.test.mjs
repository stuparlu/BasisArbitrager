/* Websocket feeds in the UI: the feed-state badge, the Websocket column of Admin > Exchanges (switch only where the adapter can stream, PATCH on change,
 * badges refreshed in place by the state push) and the Live feeds card of Admin > Overview (master switch, per exchange table). */
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><body></body>', {url: 'http://app.test/', pretendToBeVisual: true});
const g = globalThis;
for (const k of ['window', 'document', 'location', 'HTMLElement', 'Node']) Object.defineProperty(g, k, {value: dom.window[k], configurable: true, writable: true});
Object.defineProperty(g, 'navigator', {value: dom.window.navigator, configurable: true});
let socks = [];
class FakeWS { constructor(u) { this.sent = []; this.readyState = 1; socks.push(this); } send(t) { this.sent.push(JSON.parse(t)); } close() { this.readyState = 3; this.onclose?.({code: 1000}); } push(m) { this.onmessage?.({data: JSON.stringify(m)}); } }
g.WebSocket = FakeWS;
const calls = [];
let exchanges = [
  {id: 1, name: 'binance', kind: 'cex', api_base: 'https://api.binance.com', enabled: true, stream_enabled: false, fetcher: true, streamable: true, stream_state: 'off', accounts_count: 0, markets_count: 2},
  {id: 2, name: 'jupiter', kind: 'dex', api_base: 'https://lite-api.jup.ag', enabled: true, stream_enabled: false, fetcher: true, streamable: false, stream_state: 'unsupported', accounts_count: 0, markets_count: 1}];
g.fetch = async (url, opt = {}) => {
  calls.push((opt.method || 'GET') + ' ' + url + (opt.body ? ' ' + opt.body : '')); const j = x => ({ok: true, json: async () => x});
  if (url.endsWith('/exchanges')) return j(exchanges);
  if (opt.method === 'PATCH' && url.includes('/exchanges/')) { const b = JSON.parse(opt.body); const e = exchanges.find(x => url.endsWith('/' + x.id)); Object.assign(e, b); return j(e); }
  if (url.endsWith('/feeds')) return j({feeds: {enabled: JSON.parse(opt.body).enabled, exchanges: {}}});
  if (url.endsWith('/settings')) return j([
    {key: 'feed.enabled', group: 'Live feeds', label: 'Master', help: '', type: 'bool', unit: '', min: null, max: null, default: false, value: false, is_default: true},
    {key: 'feed.binance.max_streams', group: 'Feed: Binance', label: 'Streams per connection', help: 'h', type: 'int', unit: '', min: 1, max: 100, default: 50, value: 50, is_default: true},
    {key: 'feed.binance.max_books', group: 'Feed: Binance', label: 'Max live books streamed', help: 'h', type: 'int', unit: '', min: 0, max: 10, default: 10, value: 10, is_default: true},
    {key: 'feed.jupiter.max_streams', group: 'Feed: Jupiter', label: 'must not show on Exchanges', help: '', type: 'int', unit: '', min: 1, max: 9, default: 1, value: 1, is_default: true}]);
  if (url.includes('/database')) return j({engine: 'postgres', size_bytes: 1, rows: {quote_history: 0}});
  return j([]); };
const ok = (c, m) => { if (!c) { console.error('FAIL', m); process.exitCode = 1; } else console.log('ok  ', m); };
const wait = ms => new Promise(r => setTimeout(r, ms));
const { socket } = await import('../../frontend/js/core/socket.js'); const { setMe } = await import('../../frontend/js/core/session.js');
setMe({id: 1, username: 'admin', is_admin: true}); socket.start(); const ws = socks[0]; ws.push({op: 'ready'});

// ---- the badge
{
  const { FeedState, updateFeedStates } = await import('../../frontend/js/components/feed-state.js');
  const tone = s => FeedState('x', s).className;
  ok(tone('live').includes('badge--ok') && tone('stale').includes('badge--bad') && tone('error').includes('badge--bad') && !tone('off').includes('badge--'), 'badge tones: live green, stale/error red, the rest neutral');
  const root = document.createElement('div'); root.append(FeedState('bybit', 'off'), FeedState('binance', 'off'));
  const before = root.firstChild; updateFeedStates(root, {bybit: {state: 'live'}}); 
  ok(root.textContent === 'livebinance'.replace('binance', 'off'), 'only the changed exchange is replaced: ' + root.textContent);
  ok(root.firstChild !== before && root.lastChild.textContent === 'off', 'the other badge is untouched');
}
// ---- Admin > Exchanges
{
  const { createExchanges } = await import('../../frontend/js/pages/admin/views/exchanges.js');
  const v = createExchanges(); document.body.append(v.el); v.show(); await wait(50);
  const rows = [...v.el.querySelectorAll('tbody tr')]; const th = [...v.el.querySelectorAll('th')].map(t => t.textContent);
  ok(th.includes('Websocket'), 'Exchanges has a Websocket column');
  ok(rows[0].querySelector('input[type=checkbox]') && rows[0].textContent.includes('off'), 'binance (streamable): a switch and the state badge');
  ok(!rows[1].textContent.includes('off') && rows[1].textContent.includes('not supported'), 'jupiter (no websocket): "not supported", no switch for it');
  ok(rows[1].querySelectorAll('input[type=checkbox]').length === 1, 'jupiter row has only the Enabled box');
  const box = rows[0].querySelector('input[type=checkbox]'); box.checked = true; box.dispatchEvent(new dom.window.Event('change', {bubbles: true})); await wait(80);
  ok(calls.some(c => c.startsWith('PATCH') && c.includes('/exchanges/1') && c.includes('"stream_enabled":true')), 'ticking the switch PATCHes stream_enabled=true: ' + calls.filter(c => c.startsWith('PATCH')).join('|'));
  ws.push({op: 'state', feeds: {enabled: true, exchanges: {binance: {state: 'live'}}}});
  ok(v.el.querySelector('[data-feed=binance]').textContent === 'live' && v.el.querySelectorAll('input[type=checkbox]').length === 3, 'a state push turns the badge to live without redrawing the table');
  const cards = [...v.el.querySelectorAll('.card')].map(c => c.textContent);
  ok(cards.some(t => t.includes('Websocket limits: binance') && t.includes('Streams per connection') && t.includes('Max live books streamed')), 'a streamable exchange has a card with its limits');
  ok(!cards.some(t => t.includes('Websocket limits: jupiter')) && !v.el.textContent.includes('must not show'), 'an exchange without websocket has no limits card');
  const toggles = [...v.el.querySelectorAll('.card__toggle')].map(t => t.textContent);
  ok(!toggles.some(t => t.includes('Exchanges') && !t.includes('limits')) && toggles.some(t => t.includes('Add exchange')) && toggles.some(t => t.includes('limits: binance')), 'every card folds except the main Exchanges list');
  const limits = () => [...v.el.querySelectorAll('.card--collapsible')].find(c => c.textContent.includes('limits: binance'));
  ok(limits().querySelector('.card__body').hidden === true && limits().querySelector('.card__toggle').getAttribute('aria-expanded') === 'false', 'limits cards start folded');
  limits().querySelector('.card__toggle').click();
  ok(limits().querySelector('.card__body').hidden === false && limits().querySelector('.card__toggle').getAttribute('aria-expanded') === 'true', 'the heading unfolds it');
  ws.push({op: 'changed', what: 'exchanges'}); await wait(80);
  ok(limits().querySelector('.card__body').hidden === false, 'it stays unfolded when a push redraws the page');
  limits().querySelector('.card__toggle').click(); ok(limits().querySelector('.card__body').hidden === true, 'and folds again');
  v.hide();
}
// ---- Admin > Settings: exchange limits are not listed there
{
  const { createSettings } = await import('../../frontend/js/pages/admin/views/settings.js');
  const v = createSettings(); document.body.append(v.el); v.show(); await wait(50);
  ok(v.el.textContent.includes('Live feeds') && !v.el.textContent.includes('Streams per connection') && !v.el.textContent.includes('Feed: Binance'), 'Settings keeps the global feed switch but not per-exchange limits');
}
// ---- Admin > Overview
{
  const { createGeneral } = await import('../../frontend/js/pages/admin/views/general.js');
  const v = createGeneral(); document.body.append(v.el); v.show(); await wait(50);
  ok(v.el.textContent.includes('Live feeds') && [...v.el.querySelectorAll('button')].some(b => b.textContent === 'Start feeds'), 'Overview has the Live feeds card with a Start feeds button');
  const now = Date.now(); const conn = {group: 'spot', topics: 2, state: 'live', error: null, reconnects: 1, last_message_ms: now - 3000};
  ws.push({op: 'state', now, collecting: true, interval_s: 10, runs: 1, feeds: {enabled: true, exchanges: {
    binance: {supported: true, active: true, enabled: true, markets: 2, capped: 0, state: 'live', streaming: 2, connections: [conn]},
    bybit: {supported: true, active: true, enabled: true, markets: 3, capped: 1, state: 'error', streaming: 0, connections: [{...conn, state: 'error', error: 'SSLCertVerificationError: x', last_message_ms: null}]}}}});
  const text = v.el.textContent;
  ok([...v.el.querySelectorAll('button')].some(b => b.textContent === 'Stop feeds'), 'master button says Stop feeds while enabled');
  ok(/binance.*live.*2 of 2/.test(text) && /3s ago/.test(text), 'binance row: live, 2 of 2 streaming, last message 3s ago');
  ok(/bybit.*error.*0 of 3/.test(text) && text.includes('SSLCertVerificationError: x'), 'bybit row: error with its message, 1 market over the cap shown');
  const btn = [...v.el.querySelectorAll('button')].find(b => b.textContent === 'Stop feeds'); btn.click(); await wait(80);
  ok(calls.some(c => c.startsWith('POST') && c.endsWith('/feeds {"enabled":false}')), 'clicking it POSTs /api/feeds {enabled:false}');
  v.hide();
}
console.log(process.exitCode ? 'FAILED' : 'ALL OK'); socket.stop(); process.exit(process.exitCode ?? 0);
