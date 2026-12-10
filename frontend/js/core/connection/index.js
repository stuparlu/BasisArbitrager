/* The live connection to the backend (/api/ws): ONE websocket per tab, shared by every view. It is the only source of live data
 * (dashboard, collector state, order books) and of "something was edited" notices; there is no polling fallback.
 *
 *   const off = socket.subscribe(VocabularyLiterals.TOPICS.dashboard, {user_id: 1}, msg => ...);   // full current state at once, then on every change
 *   off();                                                                   // unsubscribe
 *
 * The page is not usable without the connection, so it reconnects by itself (backoff + jitter) and resubscribes everything, which brings a fresh
 * snapshot for every topic. `onStatus(fn)` reports connected/disconnected so the shell can show a banner.
 * Close code 4401 = session ended, 4403 = refused (retrying cannot help).
 * ONE instance (`socket`, at the bottom); every operation is a method of it. */
import { S } from '../../common/literals/index.js';
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import {CountLiterals} from '../../common/literals/counts/CountLiterals.js';
import {RatioLiterals} from '../../common/literals/ratios/RatioLiterals.js';
import {TimeLiterals} from '../../common/literals/time/TimeLiterals.js';
import {VocabularyLiterals} from '../../common/literals/vocabulary/VocabularyLiterals.js';

export class Socket {
  constructor() {
    this.entries = new Map();            // server key -> {topic, params, handlers: Set}
    this.statusFns = new Set();
    this.ws = null;
    this.ready = false;
    this.retries = 0;
    this.started = false;
    this.reconnectTimer = null;
    this.lastSeen = 0;
    this.watchdog = null;
    this.unauthorized = null;
    this.refused = null;
  }

  /** Key the server uses for a subscription (service/live.py parse). */
  _keyOf(topic, p) {
    return topic === VocabularyLiterals.TOPICS.dashboard ? `dashboard:${p.user_id}`
      : topic === VocabularyLiterals.TOPICS.book ? `book:${p.market_id}:${p.depth}` : topic;
  }

  _send(obj) { if (this.ws && this.ready && this.ws.readyState === 1) this.ws.send(JSON.stringify(obj)); }

  _setStatus(connected) {
    this.statusFns.forEach(fn => { try { fn(connected, this.refused); } catch { /* a listener must not break the connection */ } });
  }

  _dispatch(msg) {
    const targets = [];
    if (msg.op === VocabularyLiterals.TOPICS.dashboard) targets.push(this.entries.get(`dashboard:${msg.user_id}`));
    else if (msg.op === VocabularyLiterals.TOPICS.book) { for (const e of this.entries.values()) if (e.topic === VocabularyLiterals.TOPICS.book && e.params.market_id === msg.market_id) targets.push(e); }
    else if (msg.op === VocabularyLiterals.TOPICS.state || msg.op === VocabularyLiterals.TOPICS.changed) targets.push(this.entries.get(msg.op));
    else if (msg.op === VocabularyLiterals.OPERATIONS.error) console.warn('live:', msg.message);
    for (const e of targets) if (e) for (const fn of [...e.handlers]) { try { fn(msg); } catch (err) { console.error(err); } }
  }

  _open() {
    clearTimeout(this.reconnectTimer);
    this.ready = false;
    this.ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}${ApiRouteLiterals.WEBSOCKET}`);
    const mine = this.ws;
    this.ws.onmessage = ev => {
      if (mine !== this.ws) return;
      this.lastSeen = Date.now(); let msg; try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.op === VocabularyLiterals.OPERATIONS.ready) { this.ready = true; this.retries = 0; this.refused = null; this._setStatus(true); for (const e of this.entries.values()) this._send({op: VocabularyLiterals.OPERATIONS.sub, topic: e.topic, ...e.params}); return; }
      if (msg.op !== VocabularyLiterals.OPERATIONS.pong) this._dispatch(msg);
    };
    this.ws.onclose = ev => {
      if (mine !== this.ws) return;
      const was = this.ready; this.ws = null; this.ready = false;
      if (ev.code === VocabularyLiterals.CLOSE_SESSION_ENDED) { this.started = false; this.unauthorized?.(); return; }          // the session ended: back to the login page
      if (ev.code === VocabularyLiterals.CLOSE_REFUSED) { this.started = false; this.refused = ev.reason || S.messages.core.socket.msg.forbidden; this._setStatus(false); return; }    // not allowed: retrying cannot help
      if (was || this.retries === 0) this._setStatus(false);
      if (this.started) {
        this.retries++;
        const wait = Math.min(TimeLiterals.SOCKET_MAX_BACKOFF_MS, TimeLiterals.SOCKET_BACKOFF_BASE_MS * 2 ** Math.min(this.retries, CountLiterals.SOCKET_BACKOFF_MAX_DOUBLING));
        this.reconnectTimer = setTimeout(() => this._open(), wait * (RatioLiterals.SOCKET_BACKOFF_JITTER_LOW + Math.random() * RatioLiterals.SOCKET_BACKOFF_JITTER_SPREAD));
      }
    };
    this.ws.onerror = () => { /* onclose follows */ };
  }

  /** Connect (idempotent). Call once after login. */
  start() {
    if (this.started) return; this.started = true; this.refused = null;
    this._open();
    this.watchdog = setInterval(() => {                                                // a dead connection (laptop sleep, proxy drop) must not look alive
      if (!this.ready) return;
      if (Date.now() - this.lastSeen > TimeLiterals.SOCKET_SILENT_MS) { this.ws?.close(); return; }
      this._send({op: VocabularyLiterals.OPERATIONS.ping});
    }, TimeLiterals.SOCKET_PING_MS);
    document.addEventListener('visibilitychange', () => { if (!document.hidden && this.started && !this.ws) { this.retries = 0; this._open(); } });
  }

  stop() {
    this.started = false; clearTimeout(this.reconnectTimer); clearInterval(this.watchdog); this.ready = false;
    const w = this.ws; this.ws = null; w?.close();
  }

  connected() { return this.ready; }

  onStatus(fn) { this.statusFns.add(fn); return () => this.statusFns.delete(fn); }

  onUnauthorized(fn) { this.unauthorized = fn; }

  /** Subscribe; handler(msg) gets every message of this subscription (the first one is the full snapshot). Returns the unsubscribe function. */
  subscribe(topic, params, handler) {
    const key = this._keyOf(topic, params);
    let e = this.entries.get(key);
    if (!e) { e = {topic, params, handlers: new Set()}; this.entries.set(key, e); }
    e.handlers.add(handler);
    this._send({op: VocabularyLiterals.OPERATIONS.sub, topic, ...params});               // idempotent on the server; asks for a fresh snapshot for this handler
    return () => {
      e.handlers.delete(handler);
      if (!e.handlers.size && this.entries.get(key) === e) { this.entries.delete(key); this._send({op: VocabularyLiterals.OPERATIONS.unsub, topic, ...params}); }
    };
  }
}

export const socket = new Socket();
