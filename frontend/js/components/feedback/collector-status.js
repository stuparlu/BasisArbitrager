import { h, render } from '../../core/dom/build.js';
import { S, fill } from '../../common/literals/index.js';
import { Lifecycle } from '../../core/view/lifecycle.js';
import {VocabularyLiterals} from '../../common/literals/vocabulary/VocabularyLiterals.js';

/** Collector status dot for a page header ('● collecting every 5s' / '● collector is off'). Fed by the live `state` topic between start() and stop(). */
export function CollectorStatus() {
  const life = new Lifecycle(), el = h('span', {class: 'status'});
  const show = s => render(el, s.collecting ? h('span', {class: 'pos', text: fill(S.messages.components.collectorStatus.msg.collecting, {seconds: s.interval_s})}) : h('span', {class: 'neg', text: S.messages.components.collectorStatus.msg.off}));
  return {
    el,
    start() { life.stop(); life.live(VocabularyLiterals.TOPICS.state, {}, show); },
    stop() { life.stop(); },
  };
}
