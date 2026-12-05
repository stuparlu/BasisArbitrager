import { socket } from './socket.js';

/** Timers, window listeners and live subscriptions owned by one view: started in show(), all removed by stop() in hide(). */
export function lifecycle() {
  const timers = [], undo = [];
  let stopped = false;
  return {
    /** Call fn repeatedly. ms is a number, or a function returning the period (read again before every tick, so a changed setting applies at once). */
    every(ms, fn) {
      stopped = false;
      const period = () => typeof ms === 'function' ? ms() : ms;
      const id = {t: null}; timers.push(id);
      const tick = () => { id.t = setTimeout(() => { if (stopped) return; try { fn(); } finally { if (!stopped) tick(); } }, period()); };
      tick();
    },
    /** Subscribe to a live topic (dashboard, state, book) until stop(): handler(msg) gets the snapshot first, then every change the server pushes. */
    live(topic, params, handler) { stopped = false; undo.push(socket.subscribe(topic, params, handler)); },
    /** Call fn() when somebody (this tab included) edited one of `what` (users, exchanges, accounts, pairs, markets, watchlist, settings, ...). */
    changed(what, fn) { stopped = false; const set = new Set([].concat(what)); undo.push(socket.subscribe('changed', {}, m => { if (set.has(m.what)) fn(m); })); },
    on(target, ev, fn) { target.addEventListener(ev, fn); undo.push(() => target.removeEventListener(ev, fn)); },
    stop() { stopped = true; timers.splice(0).forEach(id => clearTimeout(id.t)); undo.splice(0).forEach(f => f()); },
  };
}
