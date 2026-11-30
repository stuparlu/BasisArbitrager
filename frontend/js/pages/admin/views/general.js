import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button, setLabel, setVariant } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable } from '../../../components/data-table.js';
import { NumberField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { StatsRow } from '../../../components/stats.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';

/** Overview counts, collector control and retention, exchange adapter status. Uses existing endpoints only. */
export function createGeneral() {
  const life = lifecycle();
  const status = h('p', {class: 'mut'}), overview = h('div'), adapters = h('div');
  const toggle = Button({label: 'Start collecting', onClick: toggleCollector});
  const interval = new NumberField({label: 'Interval (s)', min: 5, max: 3600}), days = new NumberField({label: 'Keep history (days)', min: 1, max: 90});
  const settings = Form({onSubmit: save}, interval.el, days.el, Button({label: 'Save settings', variant: 'secondary', submit: true}));
  const el = h('section', {}, h('h1', {text: 'Overview & collector'}),
    Card({title: 'Overview'}, overview),
    Card({title: 'Collector'}, status, h('div', {class: 'toolbar'}, toggle), settings,
      Note('The collector fetches quotes for every enabled watchlist row. History older than the retention period is pruned automatically.')),
    Card({title: 'Exchange adapters'}, adapters, Note('An exchange needs an adapter in backend/engine/exchanges/ before pairs can use it.')));

  async function loadState() {
    const s = await api.state();
    render(status, s.collecting ? h('span', {class: 'pos', text: `● collecting every ${s.interval_s}s`}) : h('span', {class: 'neg', text: '● collector is off'}),
      ` · ${s.runs} runs${s.took_s != null ? `, last ${s.took_s}s` : ''}`);
    setLabel(toggle, s.collecting ? 'Stop collecting' : 'Start collecting'); setVariant(toggle, s.collecting ? 'danger' : 'primary');
    const editing = el.contains(document.activeElement) && document.activeElement instanceof HTMLInputElement;     // do not overwrite what the admin is typing
    if (!editing) { interval.value = s.interval_s; days.value = s.history_days; }
  }

  async function loadOverview() {
    const [users, exchanges, accounts, pairs] = await Promise.all([api.users.list(), api.exchanges.list(), api.accounts.list(null), api.pairs.list()]);
    render(overview, StatsRow([
      {label: 'Users', value: users.length}, {label: 'Exchanges', value: exchanges.length}, {label: 'Accounts', value: accounts.length}, {label: 'Pairs', value: pairs.length},
      {label: 'Markets', value: pairs.reduce((n, p) => n + p.markets.length, 0)}]));
    render(adapters, DataTable({rows: exchanges, empty: 'no exchanges', columns: [
      {label: 'Exchange', key: 'name', align: 'left'}, {label: 'Kind', key: 'kind'},
      {label: 'Adapter', render: e => Badge(e.fetcher ? 'ready' : 'missing', e.fetcher ? 'ok' : 'bad')},
      {label: 'Enabled', render: e => e.enabled ? 'yes' : 'no'}, {label: 'Markets', key: 'markets_count'}]}));
  }

  async function toggleCollector() {
    const on = toggle.textContent.startsWith('Start');
    await act(() => api.settings({collecting: on}), on ? 'Collecting' : 'Stopped'); loadState();
  }
  async function save() {
    if (await act(() => api.settings({interval_s: interval.number, history_days: days.number}), 'Settings saved')) loadState();
  }

  const fail = e => toast(e.message, 'bad');
  return {
    id: 'general', label: 'Overview & collector', el,
    show() { life.stop(); loadState().catch(fail); loadOverview().catch(fail); life.every(3000, () => { if (!document.hidden) loadState().catch(() => {}); }); },
    hide() { life.stop(); },
  };
}
