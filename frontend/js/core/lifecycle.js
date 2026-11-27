/** Timers and window listeners owned by one view: started in show(), all removed by stop() in hide(). */
export function lifecycle() {
  const timers = [], undo = [];
  return {
    every(ms, fn) { timers.push(setInterval(fn, ms)); },
    on(target, ev, fn) { target.addEventListener(ev, fn); undo.push(() => target.removeEventListener(ev, fn)); },
    stop() { timers.splice(0).forEach(clearInterval); undo.splice(0).forEach(f => f()); },
  };
}
