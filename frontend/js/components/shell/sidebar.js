import { h } from '../../core/dom/build.js';

/** Left navigation. items: [{id, label, icon, href}]; footer: node shown at the bottom. Returns {el, setActive(id)}. */
export function Sidebar({brand, subtitle = '', items, footer = null}) {
  const links = new Map(items.map(i => [i.id, h('a', {class: 'sidebar__item', href: i.href}, h('i', {text: i.icon ?? ''}), i.label)]));
  const el = h('aside', {class: 'sidebar'},
    h('div', {class: 'sidebar__brand'}, brand, subtitle ? h('span', {text: subtitle}) : null),
    h('nav', {class: 'sidebar__nav'}, [...links.values()]),
    h('div', {class: 'sidebar__foot'}, footer));
  return {el, setActive(id) { links.forEach((a, k) => a.classList.toggle('is-active', k === id)); }};
}
