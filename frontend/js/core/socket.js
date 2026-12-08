/* The live connection to the backend (/api/ws): ONE websocket per tab, shared by every view. It is the only source of live data
 * (dashboard, collector state, order books) and of "something was edited" notices; there is no polling fallback.
 *
 *   const off = socket.subscribe('dashboard', {user_id: 1}, msg => ...);   // the server answers with the full current state at once, then on every change
 *   off();                                                                   // unsubscribe
 *
 * The page is not usable without the connection, so it reconnects by itself (backoff + jitter) and resubscribes everything, which brings a fresh
 * snapshot for every topic. `onStatus(fn)` reports connected/disconnected so the shell can show a banner. Close code 4401 = session ended. */
const PING_MS = 20_000, SILENT_MS = 50_000, MAX_BACKOFF_MS = 15_000;

const entries = new Map();            // server key -> {topic, params, handlers: Set}
const statusFns = new Set();
let ws = null, ready = false, retries = 0, started = false, reconnectTimer = null, lastSeen = 0, watchdog = null, unauthorized = null, refused = null;

/** Key the server uses for a subscription (service/live.py parse). */
const keyOf = (topic, p) => topic === 'dashboard' ? `dashboard:${p.user_id}` : topic === 'book' ? `book:${p.market_id}:${p.depth}` : topic;

const send = obj => { if (ws && ready && ws.readyState === 1) ws.send(JSON.stringify(obj)); };
const setStatus = connected => statusFns.forEach(fn => { try { fn(connected, refused); } catch { /* a listener must not break the connection */ } });

function dispatch(msg) {
  const targets = [];
  if (msg.op === 'dashboard') targets.push(entries.get(`dashboard:${msg.user_id}`));
  else if (msg.op === 'book') { for (const e of entries.values()) if (e.topic === 'book' && e.params.market_id === msg.market_id) targets.push(e); }
  else if (msg.op === 'state' || msg.op === 'changed') targets.push(entries.get(msg.op));
  else if (msg.op === 'error') console.warn('live:', msg.message);
  for (const e of targets) if (e) for (const fn of [...e.handlers]) { try { fn(msg); } catch (err) { console.error(err); } }
}

function open() {
  clearTimeout(reconnectTimer); ready = false;
  ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`);
  const mine = ws;
  ws.onmessage = ev => {
    if (mine !== ws) return;
    lastSeen = Date.now(); let msg; try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.op === 'ready') { ready = true; retries = 0; refused = null; setStatus(true); for (const e of entries.values()) send({op: 'sub', topic: e.topic, ...e.params}); return; }
    if (msg.op !== 'pong') dispatch(msg);
  };
  ws.onclose = ev => {
    if (mine !== ws) return;
    const was = ready; ws = null; ready = false;
    if (ev.code === 4401) { started = false; unauthorized?.(); return; }          // the session ended: back to the login page
    if (ev.code === 4403) { started = false; refused = ev.reason || S.core.socket.msg.forbidden; setStatus(false); return; }    // not allowed: retrying cannot help
    if (was || retries === 0) setStatus(false);
    if (started) { retries++; reconnectTimer = setTimeout(open, Math.min(MAX_BACKOFF_MS, 500 * 2 ** Math.min(retries, 6)) * (0.7 + Math.random() * 0.6)); }
  };
  ws.onerror = () => { /* onclose follows */ };
}

export const socket = {
  /** Connect (idempotent). Call once after login. */
  start() {
    if (started) return; started = true; refused = null;
    open();
    watchdog = setInterval(() => {                                                // a dead connection (laptop sleep, proxy drop) must not look alive
      if (!ready) return;
      if (Date.now() - lastSeen > SILENT_MS) { ws?.close(); return; }
      send({op: 'ping'});
    }, PING_MS);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && started && !ws) { retries = 0; open(); } });
  },
  stop() { started = false; clearTimeout(reconnectTimer); clearInterval(watchdog); ready = false; const w = ws; ws = null; w?.close(); },
  connected: () => ready,
  onStatus(fn) { statusFns.add(fn); return () => statusFns.delete(fn); },
  onUnauthorized(fn) { unauthorized = fn; },
  /** Subscribe; handler(msg) gets every message of this subscription (the first one is the full snapshot). Returns the unsubscribe function. */
  subscribe(topic, params, handler) {
    const key = keyOf(topic, params);
    let e = entries.get(key);
    if (!e) { e = {topic, params, handlers: new Set()}; entries.set(key, e); }
    e.handlers.add(handler);
    send({op: 'sub', topic, ...params});                                          // idempotent on the server; asks for a fresh snapshot for this handler
    return () => {
      e.handlers.delete(handler);
      if (!e.handlers.size && entries.get(key) === e) { entries.delete(key); send({op: 'unsub', topic, ...params}); }
    };
  },
};
