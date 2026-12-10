import { h } from '../../core/dom/build.js';

const TABLES = new WeakSet();          // wrappers made by DataTable(): showTable() reuses only these

function fill(table, {columns, rows = [], empty = '', rowClass = null, class: cls = null, minWidth = null}, ctx) {
  const head = h('tr', {}, columns.map(c => h('th', {class: c.align === 'left' ? 'l' : null, text: c.label ?? '', style: c.width ? {width: c.width} : null})));
  const body = rows.length
    ? rows.map(r => h('tr', {class: rowClass?.(r, ctx), 'data-id': r.id}, columns.map(c =>
        h('td', {class: [c.align === 'left' && 'l', c.class, c.cellClass?.(r, ctx)]}, c.render ? c.render(r, ctx) : r[c.key]))))
    : [h('tr', {}, h('td', {class: 'mut l', colSpan: columns.length, text: empty}))];
  table.className = ['table', cls].filter(Boolean).join(' ');
  table.style.minWidth = minWidth ?? '';
  table.replaceChildren(h('thead', {}, head), h('tbody', {}, body));
}

/** Data table. columns: [{label, key | render(row, ctx) -> node/text, align: 'left' | 'right', cellClass(row, ctx), class}].
 *  Optional: column `width` ('110px', first/flexible column has none) and table option `minWidth`; with class 'table--fixed' (table-layout: fixed) the columns then have
 *  the SAME widths in every table that uses the same config (cards that must line up).
 *  rows: array; each <tr> gets data-id = row.id. rowClass(row, ctx) adds classes; empty is shown when there are no rows.
 *  Returns the scrolling wrapper. A live view keeps that wrapper and calls updateTable() / showTable() on a push: the wrapper (and
 *  its scroll position) is never replaced, only the rows inside the <table>. */
export function DataTable(opts = {}, ctx) {
  const table = h('table');
  fill(table, opts, ctx);
  // the wrapper scrolls horizontally on narrow screens; callers must NOT add their own .table-wrap
  const wrap = h('div', {class: 'table-wrap'}, table);
  TABLES.add(wrap);
  return wrap;
}

/** Redraw a DataTable() in place with new options (columns may change); its scroll position is kept. `ctx` is passed to render/rowClass/cellClass. */
export function updateTable(wrap, opts, ctx) { fill(wrap.firstElementChild, opts, ctx); return wrap; }

/** Put a table into `host`: the first call creates it, every later call updates it in place (host must hold only this table). */
export function showTable(host, opts, ctx) {
  const wrap = host.firstElementChild;
  if (host.childElementCount === 1 && wrap && TABLES.has(wrap)) updateTable(wrap, opts, ctx);
  else host.replaceChildren(DataTable(opts, ctx));
}

/** Column for row actions (buttons). */
export const actionsColumn = render => ({label: '', render, class: 'act'});
