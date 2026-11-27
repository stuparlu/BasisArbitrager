import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm, askInput } from '../../../components/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';

const KINDS = ['cex', 'dex'].map(k => ({value: k, label: k}));

/** Exchanges the app knows. Adding one only creates the row; it needs an adapter in backend/engine/exchanges/ before pairs can use it. */
export function createExchanges() {
  let exchanges = [];
  const tableHost = h('div');
  const name = new TextField({label: 'Name', placeholder: 'okx'}), kind = new SelectField({label: 'Kind', options: KINDS});
  const base = new TextField({label: 'API base URL', placeholder: 'https://www.okx.com', width: 'wide'});
  const form = Form({onSubmit: add}, name.el, kind.el, base.el, Button({label: 'Add exchange', submit: true}));
  const el = h('section', {}, h('h1', {text: 'Exchanges'}), Card({title: 'Exchanges'}, tableHost),
    Card({title: 'Add exchange'}, form, h('p', {class: 'mut'}, 'Adding an exchange only creates the row. It needs an adapter in ', h('code', {text: 'backend/engine/exchanges/'}), ' before pairs can use it.')));

  async function load() { exchanges = await api.exchanges.list(); draw(); }

  function draw() {
    render(tableHost, DataTable({rows: exchanges, empty: 'no exchanges', columns: [
      {label: 'ID', key: 'id'}, {label: 'Name', key: 'name', align: 'left'}, {label: 'Kind', key: 'kind'},
      {label: 'API base', align: 'left', render: e => h('code', {text: e.api_base})},
      {label: 'Fetcher', render: e => Badge(e.fetcher ? 'ready' : 'missing', e.fetcher ? 'ok' : 'bad')},
      {label: 'Accounts', key: 'accounts_count'}, {label: 'Markets', key: 'markets_count'},
      {label: 'Enabled', render: e => new CheckboxField({checked: e.enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(e => [
        Button({label: 'Edit URL', variant: 'secondary', size: 'sm', onClick: () => editUrl(e)}),
        Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(e)}),
      ]),
    ]}));
  }

  async function editUrl(e) {
    const u = await askInput(`API base URL for ${e.name}:`, e.api_base, 'Edit API URL');
    if (u != null && await act(() => api.exchanges.patch(e.id, {api_base: u}), 'Saved')) load();
  }
  async function remove(e) {
    if (!await askConfirm(`Delete exchange "${e.name}"?\n\nThis also deletes ${e.accounts_count} account(s) with their credentials and ${e.markets_count} market(s), and removes it from watchlists. This cannot be undone.`, 'Delete exchange')) return;
    if (await act(() => api.exchanges.remove(e.id), `${e.name} deleted`)) load();
  }
  async function add() {
    if (await act(() => api.exchanges.add({name: name.value, kind: kind.value, api_base: base.value}), 'Exchange added')) { name.clear(); base.clear(); load(); }
  }

  return {id: 'exchanges', label: 'Exchanges', el, show() { load().catch(e => toast(e.message, 'bad')); }, hide() {}};
}
