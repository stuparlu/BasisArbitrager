import { h } from '../core/dom.js';

/** Data table. columns: [{label, key | render(row) -> node/text, align: 'left' | 'right', cellClass(row), class}].
 *  rows: array; each <tr> gets data-id = row.id. rowClass(row) adds classes; empty is shown when there are no rows. */
export function DataTable({columns, rows, empty = '', rowClass = null, class: cls = null} = {}) {
  const head = h('tr', {}, columns.map(c => h('th', {class: c.align === 'left' ? 'l' : null, text: c.label ?? ''})));
  const body = rows.length
    ? rows.map(r => h('tr', {class: rowClass?.(r), 'data-id': r.id}, columns.map(c =>
        h('td', {class: [c.align === 'left' && 'l', c.class, c.cellClass?.(r)]}, c.render ? c.render(r) : r[c.key]))))
    : [h('tr', {}, h('td', {class: 'mut l', colSpan: columns.length, text: empty}))];
  // the wrapper scrolls horizontally on narrow screens; callers must NOT add their own .table-wrap
  return h('div', {class: 'table-wrap'}, h('table', {class: ['table', cls]}, h('thead', {}, head), h('tbody', {}, body)));
}

/** Column for row actions (buttons). */
export const actionsColumn = render => ({label: '', render, class: 'act'});
