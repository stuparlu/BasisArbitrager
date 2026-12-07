import { api } from '../../../api/index.js';
import { Badge, Chips } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { Dropdown } from '../../../components/dropdown.js';
import { CheckGroup, CheckboxField, NumberField, SelectField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { askConfirm } from '../../../components/dialog.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { session } from '../../../core/session.js';

/** What the active user watches: add / pause / remove rows, min gap and the exchanges compared. */
export function createWatchlist() {
  let watches = [], pairs = [], exchanges = [];
  const editing = new Map();                         // watch id -> CheckGroup while its exchanges are being edited
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;
  const exOptions = pair => (pair?.supported_exchanges || []).map(i => ({value: i, label: exName(i)}));

  const scope = h('span', {class: 'mut'}), tableHost = h('div');
  const pair = new SelectField({label: 'Pair', options: []}).onChange(() => syncExchanges());
  const exch = new CheckGroup({empty: 'this pair has no markets yet'});
  const gap = new NumberField({label: 'Min gap (bps)', min: 0, step: 0.5, value: 0});
  const form = Form({onSubmit: add}, pair.el, h('div', {class: 'field'}, h('span', {text: 'Exchanges'}), exch.el), gap.el, Button({label: 'Watch', submit: true}));
  const el = h('section', {}, h('h1', {}, 'Watchlist ', scope),
    Card({title: 'Watched pairs'}, tableHost, Note('Only enabled rows are fetched and shown on the dashboard. A gap at or above "min gap" is highlighted.')),
    Card({title: 'Add to watchlist'}, form));

  function syncExchanges() {
    const p = pairs.find(x => x.id === pair.number);
    exch.setOptions(exOptions(p), p ? p.supported_exchanges : []);
  }

  const life = lifecycle();
  async function load() {
    [watches, pairs, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.pairs.list(), api.exchanges.list()]);
    scope.textContent = session.user ? `(${session.user.username})` : '';
    editing.clear(); drawTable();
    const watched = new Set(watches.map(w => w.pair_id)), avail = pairs.filter(p => !watched.has(p.id));
    pair.setOptions(avail.map(p => ({value: p.id, label: p.name})));
    if (!avail.length) pair.dropdown.setOptions([{value: '', label: '(no pairs left to watch)'}]);
    syncExchanges();
  }

  function drawTable() {
    showTable(tableHost, {rows: watches, empty: 'nothing watched yet', columns: [
      {label: 'ID', key: 'id'}, {label: 'Pair', key: 'pair', align: 'left'},
      {label: 'Exchanges', align: 'left', render: w => editing.has(w.id) ? editing.get(w.id).el : Chips(w.exchange_ids.map(i => Badge(exName(i))))},
      {label: 'Min gap bps', render: w => new NumberField({min: 0, step: 0.5, value: w.min_gap_bps}).onChange(e => patch(w, {min_gap_bps: +e.target.value || 0}, 'Saved')).el},
      {label: 'Watching', render: w => new CheckboxField({checked: w.enabled}).onChange(e => patch(w, {enabled: e.target.checked}, e.target.checked ? 'Watching' : 'Paused')).el},
      actionsColumn(w => [
        editing.has(w.id)
          ? Button({label: 'Save', variant: 'secondary', size: 'sm', onClick: () => saveExchanges(w)})
          : Button({label: 'Exchanges', variant: 'secondary', size: 'sm', onClick: () => { editing.set(w.id, new CheckGroup({options: exOptions(pairs.find(p => p.id === w.pair_id)), selected: w.exchange_ids})); drawTable(); }}),
        Button({label: 'Remove', variant: 'danger', size: 'sm', onClick: () => remove(w)}),
      ]),
    ]});

  }

  async function patch(w, body, okMsg) { await act(() => api.watchlist.patch(w.id, body), okMsg); load(); }
  async function saveExchanges(w) { if (await act(() => api.watchlist.patch(w.id, {exchange_ids: editing.get(w.id).value}), 'Saved')) load(); }
  async function remove(w) {
    if (!await askConfirm(`Stop watching ${w.pair}?`, 'Stop watching')) return;
    if (await act(() => api.watchlist.remove(w.id), 'Removed')) load();
  }
  async function add() {
    if (pair.number == null) { toast('No pair to add', 'bad'); return; }
    if (await act(() => api.watchlist.add({user_id: session.activeId, pair_id: pair.number, exchange_ids: exch.value, min_gap_bps: gap.number || 0}), 'Added to watchlist')) load();
  }

  return {id: 'watchlist', label: 'Watchlist', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['watchlist', 'pairs', 'markets', 'exchanges', 'tokens'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
