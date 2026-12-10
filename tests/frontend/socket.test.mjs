/* core/connection/index.js: connect, subscribe/unsubscribe routing, reconnect + resubscribe, close codes 4401/4403. */
import { JSDOM } from 'jsdom';
const dom = new JSDOM('<!doctype html><body></body>', {url: 'https://app.test/', pretendToBeVisual: true});
const g = globalThis;
for (const k of ['window', 'document', 'location', 'HTMLElement', 'Node']) Object.defineProperty(g, k, {value: dom.window[k], configurable: true, writable: true});
let socks = [];
class FakeWS {
  constructor(url) { this.url = url; this.sent = []; this.readyState = 1; socks.push(this); }
  send(t) { this.sent.push(JSON.parse(t)); }
  close(code = 1000, reason = '') { this.readyState = 3; this.onclose?.({code, reason}); }
  push(msg) { this.onmessage?.({data: JSON.stringify(msg)}); }
}
g.WebSocket = FakeWS;
const ok = (c, m) => { if (!c) { console.error('FAIL', m); process.exitCode = 1; } else console.log('ok  ', m); };
const wait = ms => new Promise(r => setTimeout(r, ms));

const { socket } = await import('../../frontend/js/core/connection/index.js');
const status = []; socket.onStatus((c, r) => status.push([c, r]));
let unauthorized = 0; socket.onUnauthorized(() => unauthorized++);

// subscribe BEFORE connecting: nothing is sent, everything goes out at 'ready'
const got = [], gotState = [];
const off = socket.subscribe('dashboard', {user_id: 1}, m => got.push(m));
socket.subscribe('state', {}, m => gotState.push(m));
socket.start();
const s1 = socks[0];
ok(s1.url === 'wss://app.test/api/ws', 'https page uses wss://' + ' (' + s1.url + ')');
ok(s1.sent.length === 0, 'nothing sent before ready');
s1.push({op: 'ready'});
ok(s1.sent.length === 2 && s1.sent[0].topic === 'dashboard' && s1.sent[0].user_id === 1 && s1.sent[1].topic === 'state', 'subscriptions sent at ready');
ok(status.at(-1)[0] === true, 'status connected');
s1.push({op: 'dashboard', user_id: 1, watches: [], now: 5}); s1.push({op: 'dashboard', user_id: 2, watches: []}); s1.push({op: 'state', runs: 3}); s1.push({op: 'pong'});
ok(got.length === 1 && got[0].now === 5, 'dashboard routed by user_id'); ok(gotState.length === 1, 'state routed');

// a book handler is routed by market id, unsub is sent with the last handler
const books = []; const offBook = socket.subscribe('book', {market_id: 7, depth: 20}, m => books.push(m));
ok(s1.sent.at(-1).op === 'sub' && s1.sent.at(-1).market_id === 7, 'sub sent when connected');
s1.push({op: 'book', market_id: 7, depth: 20, bids: []}); s1.push({op: 'book', market_id: 8, depth: 20});
ok(books.length === 1, 'book routed by market id');
offBook(); ok(s1.sent.at(-1).op === 'unsub' && s1.sent.at(-1).market_id === 7, 'unsub sent for the last handler');
const a = [], b = []; const o1 = socket.subscribe('changed', {}, m => a.push(m)), o2 = socket.subscribe('changed', {}, m => b.push(m));
s1.push({op: 'changed', what: 'users'}); ok(a.length === 1 && b.length === 1, 'two handlers share one subscription');
o1(); ok(s1.sent.at(-1).op === 'sub', 'first handler leaving sends no unsub'); s1.push({op: 'changed', what: 'x'}); ok(a.length === 1 && b.length === 2, 'left handler is gone');
o2(); ok(s1.sent.at(-1).op === 'unsub' && s1.sent.at(-1).topic === 'changed', 'last handler leaving unsubscribes');

// connection lost: status false, reconnect, resubscribe
s1.close(1006); ok(status.at(-1)[0] === false, 'status disconnected after drop');
await wait(1800); ok(socks.length === 2, 'reconnects by itself (' + socks.length + ' sockets)');
const s2 = socks[1]; s2.push({op: 'ready'});
ok(s2.sent.filter(m => m.op === 'sub').map(m => m.topic).sort().join() === 'dashboard,state', 'resubscribed after reconnect: ' + JSON.stringify(s2.sent));
ok(status.at(-1)[0] === true, 'status connected again');

// ended session: no reconnect, page told
s2.close(4401, 'logged out'); ok(unauthorized === 1, '4401 -> onUnauthorized'); await wait(1800); ok(socks.length === 2, 'no reconnect after 4401');
socket.start(); const s3 = socks[2]; ok(!!s3, 'start() again reconnects'); s3.close(4403, 'origin not allowed');
ok(status.at(-1)[0] === false && status.at(-1)[1] === 'origin not allowed', '4403 reports the reason and stops'); await wait(1800); ok(socks.length === 3, 'no reconnect after 4403');
socket.stop(); off();
console.log(process.exitCode ? 'FAILED' : 'ALL OK'); process.exit(process.exitCode ?? 0);
