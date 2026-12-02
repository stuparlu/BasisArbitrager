import { api } from '../api/index.js';
import { h, render } from '../core/dom.js';
import { lifecycle } from '../core/lifecycle.js';
import { ms } from '../core/settings.js';

/** Collector status dot for a page header ('● collecting every 5s' / '● collector is off'). Polls GET /api/state every ui.poll_s between start() and stop(). */
export function CollectorStatus() {
  const life = lifecycle(), el = h('span', {class: 'status'});
  async function poll() {
    if (document.hidden) return;
    try {
      const s = await api.state();
      render(el, s.collecting ? h('span', {class: 'pos', text: `● collecting every ${s.interval_s}s`}) : h('span', {class: 'neg', text: '● collector is off'}));
    } catch (e) { /* next tick retries */ }
  }
  return {
    el,
    start() { life.stop(); poll(); life.every(() => ms('ui.poll_s'), poll); },
    stop() { life.stop(); },
  };
}
