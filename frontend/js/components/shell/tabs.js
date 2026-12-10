import { h } from '../../core/dom/build.js';

/** Link tabs for the views of one page. tabs: [{id, label, href}]. Returns {el, setActive(id)}. */
export function Tabs({tabs, active = null}) {
  const links = new Map(tabs.map(t => [t.id, h('a', {class: 'tabs__tab', href: t.href, text: t.label})]));
  const api = {el: h('nav', {class: 'tabs'}, [...links.values()]), setActive(id) { links.forEach((a, k) => a.classList.toggle('is-active', k === id)); return api; }};
  return api.setActive(active);
}
