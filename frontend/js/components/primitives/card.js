import { h } from '../../core/dom/build.js';
import {IconLiterals} from '../../common/literals/icons/IconLiterals.js';

/** Boxed section. title / meta may be text or nodes; children go below the heading.
 *  collapsible: {open, onToggle(open)}: the heading becomes a toggle button and the children fold away (the caller keeps `open` across redraws). */
export function Card({title, meta, class: cls, hidden = false, collapsible = null} = {}, ...children) {
  const label = [title, meta != null ? [' ', h('span', {class: 'mut'}, meta)] : null];
  if (!collapsible) {
    const head = title != null || meta != null ? h('h2', {}, label) : null;
    return h('section', {class: ['card', cls], hidden}, head, children);
  }
  let open = !!collapsible.open;
  const body = h('div', {class: 'card__body', hidden: !open}, children);
  const caret = h('span', {class: 'card__caret', text: open ? IconLiterals.CHEVRON_DOWN : IconLiterals.CHEVRON_RIGHT});
  const toggle = h('button', {type: 'button', class: 'card__toggle', 'aria-expanded': String(open), onClick: () => {
    open = !open; body.hidden = !open; caret.textContent = open ? IconLiterals.CHEVRON_DOWN : IconLiterals.CHEVRON_RIGHT; toggle.setAttribute('aria-expanded', String(open)); collapsible.onToggle?.(open);
  }}, caret, label);
  return h('section', {class: ['card', 'card--collapsible', cls], hidden}, h('h2', {}, toggle), body);
}

/** Muted explanatory paragraph. */
export const Note = (text, cls) => h('p', {class: ['mut', cls], text});
