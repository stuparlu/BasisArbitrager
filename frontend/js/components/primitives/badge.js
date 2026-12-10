import { h } from '../../core/dom/build.js';

const TONES = {neutral: '', ok: 'badge--ok', bad: 'badge--bad'};

/** Small pill. tone: neutral | ok | bad. `content` may be text or nodes. */
export function Badge(content, tone = 'neutral') {
  if (!(tone in TONES)) throw new Error(`unknown badge tone '${tone}'`);
  return h('span', {class: ['badge', TONES[tone]]}, content);
}

/** Row of wrapped items (badges, check boxes). */
export const Chips = (...items) => h('div', {class: 'chips'}, items);
