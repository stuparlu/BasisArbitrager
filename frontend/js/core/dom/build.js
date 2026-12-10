/* Building the tree: escape, create (`h`), append children, clear and re-render a host. No framework, no build step. */
import {DomLiterals} from '../../common/literals/vocabulary/DomLiterals.js';

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

export function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c.nodeType ? c : document.createTextNode(String(c)));
  }
  return el;
}

/** h('div', {class: 'a', onClick: fn, text: 'hi'}, child, ...). Props: class (string | array), text, style (object | string), onXxx handlers,
 *  properties of the element (value, checked, disabled, hidden, type, ...), anything else becomes an attribute (data-id, for, ...). */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === DomLiterals.PROP_CLASS) el.className = Array.isArray(v) ? v.filter(Boolean).join(' ') : v;
    else if (k === DomLiterals.PROP_TEXT) el.textContent = v;
    else if (k === DomLiterals.PROP_STYLE) typeof v === 'string' ? (el.style.cssText = v) : Object.assign(el.style, v);
    else if (k.startsWith(DomLiterals.PROP_HANDLER_PREFIX) && k.length > DomLiterals.PROP_HANDLER_PREFIX.length && typeof v === 'function') el.addEventListener(k.slice(DomLiterals.PROP_HANDLER_PREFIX.length).toLowerCase(), v);
    else if (k in el) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  return append(el, children);
}

export const clear = el => { el.replaceChildren(); return el; };
export const render = (el, ...children) => { el.replaceChildren(); return append(el, children); };
