/* Tiny DOM helpers. No framework, no build step. */
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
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
    if (k === 'class') el.className = Array.isArray(v) ? v.filter(Boolean).join(' ') : v;
    else if (k === 'text') el.textContent = v;
    else if (k === 'style') typeof v === 'string' ? (el.style.cssText = v) : Object.assign(el.style, v);
    else if (k.length > 2 && k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k in el) el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  return append(el, children);
}

export const clear = el => { el.replaceChildren(); return el; };
export const render = (el, ...children) => { el.replaceChildren(); return append(el, children); };

/** Update a display-only tree in place: `host` holds one element; when `next` (a freshly built element) has the same shape (same tags, same number of children) the
 *  old nodes are KEPT and only their text / attributes are brought up to date, so scroll positions and layout of what the user is looking at survive a push; where the
 *  shape differs the subtree is replaced. Event listeners are not copied: use it for trees without handlers (order book, stat rows), never for forms. */
export function patch(host, next) {
  const cur = host.firstElementChild;
  if (host.childElementCount === 1 && host.childNodes.length === 1 && cur) sync(host, cur, next); else host.replaceChildren(next);
  return host;
}

function sync(parent, cur, next) {
  if (cur.nodeType !== next.nodeType || cur.nodeName !== next.nodeName) { parent.replaceChild(next, cur); return; }
  if (cur.nodeType === 3) { if (cur.data !== next.data) cur.data = next.data; return; }
  for (const a of [...cur.attributes]) if (!next.hasAttribute(a.name)) cur.removeAttribute(a.name);
  for (const a of next.attributes) if (cur.getAttribute(a.name) !== a.value) cur.setAttribute(a.name, a.value);
  const a = [...cur.childNodes], b = [...next.childNodes];
  if (a.length !== b.length) { cur.replaceChildren(...b); return; }
  a.forEach((c, i) => sync(cur, c, b[i]));
}
