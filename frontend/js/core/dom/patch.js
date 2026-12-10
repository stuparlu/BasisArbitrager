/* Updating a display-only tree in place: the nodes the user is looking at are KEPT and only their text/attributes change, so scroll
 * positions and layout survive a push. Event listeners are not copied: use it for trees without handlers (order book, stat rows), never for forms. */

export function patch(host, next) {
  const cur = host.firstElementChild;
  if (host.childElementCount === 1 && host.childNodes.length === 1 && cur) sync(host, cur, next); else host.replaceChildren(next);
  return host;
}

/** Where the shape differs (other tag, other number of children) the subtree is replaced. */
function sync(parent, cur, next) {
  if (cur.nodeType !== next.nodeType || cur.nodeName !== next.nodeName) { parent.replaceChild(next, cur); return; }
  if (cur.nodeType === 3) { if (cur.data !== next.data) cur.data = next.data; return; }
  for (const a of [...cur.attributes]) if (!next.hasAttribute(a.name)) cur.removeAttribute(a.name);
  for (const a of next.attributes) if (cur.getAttribute(a.name) !== a.value) cur.setAttribute(a.name, a.value);
  const a = [...cur.childNodes], b = [...next.childNodes];
  if (a.length !== b.length) { cur.replaceChildren(...b); return; }
  a.forEach((c, i) => sync(cur, c, b[i]));
}
