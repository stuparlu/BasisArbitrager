import { h } from '../../core/dom/build.js';

/** Row of headline numbers. items: [{label, value, tone: 'pos' | 'neg'}]. */
export const StatsRow = items => h('div', {class: 'stats'}, items.map(i => h('div', {}, i.label, h('b', {class: i.tone, text: String(i.value)}))));
