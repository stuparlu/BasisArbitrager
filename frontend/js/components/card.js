import { h } from '../core/dom.js';

/** Boxed section. title / meta may be text or nodes; children go below the heading. */
export function Card({title, meta, class: cls, hidden = false} = {}, ...children) {
  const head = title != null || meta != null
    ? h('h2', {}, title, meta != null ? [' ', h('span', {class: 'mut'}, meta)] : null) : null;
  return h('section', {class: ['card', cls], hidden}, head, children);
}

/** Muted explanatory paragraph. */
export const Note = (text, cls) => h('p', {class: ['mut', cls], text});
