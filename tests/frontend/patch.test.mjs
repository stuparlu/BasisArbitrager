/* core/dom/patch.js patch(): a display-only tree is updated in place (same nodes, new text/attributes), replaced only where its shape changes;
 * the order book uses it so a pushed book keeps the scroll position of what the user is reading. */
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><body></body>', {url: 'http://app.test/', pretendToBeVisual: true});
const g = globalThis;
for (const k of ['window', 'document', 'location', 'HTMLElement', 'Node']) Object.defineProperty(g, k, {value: dom.window[k], configurable: true, writable: true});
Object.defineProperty(g, 'navigator', {value: dom.window.navigator, configurable: true});
const {h} = await import('../../frontend/js/core/dom/build.js');
const {patch} = await import('../../frontend/js/core/dom/patch.js');
const {OrderBook} = await import('../../frontend/js/components/display/order-book.js');
let bad = 0; const ok = (c, m) => { console.log((c ? 'ok   ' : 'FAIL ') + m); if (!c) bad = 1; };

const tree = n => h('div', {class: 'a'}, h('table', {class: 'bk'}, ...[...Array(n)].map((_, i) => h('tr', {class: i % 2 ? 'ask' : 'bid'}, h('td', {text: `p${i}`}), h('td', {}, h('span', {text: `q${i}`}))))));
const host = h('div');
patch(host, tree(3)); const table = host.querySelector('table'), rows = [...table.rows], span = rows[1].querySelector('span');
patch(host, tree(3));
ok(host.querySelector('table') === table && [...table.rows].every((r, i) => r === rows[i]), 'the same shape keeps every node');
const t2 = tree(3); t2.querySelectorAll('td')[0].textContent = 'NEW'; t2.querySelectorAll('span')[1].textContent = 'q9'; t2.querySelectorAll('tr')[2].className = 'bid wide';
patch(host, t2);
ok(host.querySelector('table') === table && table.rows[0].cells[0].textContent === 'NEW' && rows[1].querySelector('span') === span && span.textContent === 'q9' && table.rows[2].className === 'bid wide', 'text and attributes are updated in place');
const t3 = tree(3); t3.querySelector('table').removeAttribute('class'); t3.querySelector('table').setAttribute('data-x', '1'); patch(host, t3);
ok(!table.hasAttribute('class') && table.getAttribute('data-x') === '1' && host.querySelector('table') === table, 'removed and added attributes follow');
patch(host, tree(5)); ok(host.querySelector('table') === table && table.rows.length === 5 && table.rows[4].cells[0].textContent === 'p4', 'more rows: the table stays, its rows are replaced');
patch(host, h('p', {text: 'no book'})); ok(host.children.length === 1 && host.firstElementChild.tagName === 'P', 'another root element replaces it');
const e = h('div'); patch(e, h('span', {text: 'x'})); ok(e.textContent === 'x', 'an empty host is filled');

const b = (bid, n = 4) => ({kind: 'orderbook', ts: 1, market: {pair: 'BTC/USDT', exchange: 'bybit', market_type: 'spot'}, bids: [...Array(n)].map((_, i) => [bid - i, 1 + i]), asks: [...Array(n)].map((_, i) => [bid + 1 + i, 1 + i]),
  summary: {bid, ask: bid + 1, mid: bid + 0.5, spread_bps: 99}});
const view = h('div', {class: 'scroll-x'}); patch(view, OrderBook(b(100))); const bk = view.querySelector('table.bk'); const stat = view.querySelector('.stats, .stat, div > div');
patch(view, OrderBook(b(200)));
ok(view.querySelector('table.bk') === bk && bk.querySelector('tr.mid td').textContent.startsWith('mid 200.5') && bk.rows[1].cells[0].textContent.replace(/[^0-9.]/g, '') !== '', 'a pushed order book updates the same table');
patch(view, OrderBook(b(200, 6))); ok(view.querySelector('table.bk') === bk && bk.querySelectorAll('tr.ask').length === 6, 'a deeper book (more levels) keeps the table too');
process.exit(bad);
