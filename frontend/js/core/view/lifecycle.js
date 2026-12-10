/* Timers, window listeners and live subscriptions owned by one view: started in show(), all removed by stop() in hide().
 * One instance per view (`new Lifecycle()` in View); nothing here is shared between views. */
import { socket } from '../connection/index.js';
import {VocabularyLiterals} from '../../common/literals/vocabulary/VocabularyLiterals.js';

export class Lifecycle {
  constructor() {
    this.timers = [];
    this.undo = [];
    this.stopped = false;
  }

  /** Call fn repeatedly. ms is a number, or a function returning the period (read again before every tick, so a changed setting applies at once). */
  every(ms, fn) {
    this.stopped = false;
    const period = () => typeof ms === 'function' ? ms() : ms;
    const id = {t: null};
    this.timers.push(id);
    const tick = () => { id.t = setTimeout(() => { if (this.stopped) return; try { fn(); } finally { if (!this.stopped) tick(); } }, period()); };
    tick();
  }

  /** Subscribe to a live topic (dashboard, state, book) until stop(): handler(msg) gets the snapshot first, then every change the server pushes. */
  live(topic, params, handler) {
    this.stopped = false;
    this.undo.push(socket.subscribe(topic, params, handler));
  }

  /** Call fn() when somebody (this tab included) edited one of `what` (users, exchanges, accounts, pairs, markets, watchlist, settings, ...). */
  changed(what, fn) {
    this.stopped = false;
    const set = new Set([].concat(what));
    this.undo.push(socket.subscribe(VocabularyLiterals.TOPICS.changed, {}, m => { if (set.has(m.what)) fn(m); }));
  }

  on(target, ev, fn) {
    target.addEventListener(ev, fn);
    this.undo.push(() => target.removeEventListener(ev, fn));
  }

  stop() {
    this.stopped = true;
    this.timers.splice(0).forEach(id => clearTimeout(id.t));
    this.undo.splice(0).forEach(f => f());
  }
}
