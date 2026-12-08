import { h, render } from '../core/dom.js';
import { S, fill } from '../strings.js';
import { lifecycle } from '../core/lifecycle.js';

/** Collector status dot for a page header ('● collecting every 5s' / '● collector is off'). Fed by the live `state` topic between start() and stop(). */
export function CollectorStatus() {
  const life = lifecycle(), el = h('span', {class: 'status'});
  const show = s => render(el, s.collecting ? h('span', {class: 'pos', text: fill(S.components.collectorStatus.msg.collecting, {seconds: s.interval_s})}) : h('span', {class: 'neg', text: S.components.collectorStatus.msg.off}));
  return {
    el,
    start() { life.stop(); life.live('state', {}, show); },
    stop() { life.stop(); },
  };
}
