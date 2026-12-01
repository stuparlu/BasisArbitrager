import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { askConfirm } from '../../../components/dialog.js';
import { DataTable } from '../../../components/data-table.js';
import { StatsRow } from '../../../components/stats.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { ms, loadSettings } from '../../../core/settings.js';
import { fmtBytes } from '../../../core/format.js';

/** Overview counts, collector on/off, exchange adapter status. Interval and retention live in Admin > Settings. */
export function createGeneral() {
  const life = lifecycle();
  const status = h('p', {class: 'mut'}), overview = h('div'), adapters = h('div');
  const toggle = Button({label: 'Start collecting', onClick: toggleCollector});
  const dbStatus = h('p', {class: 'mut'});
  const cleanBtn = Button({label: 'Clean up', variant: 'secondary', onClick: () => cleanUp()});
  const backupBtn = Button({label: 'Backup', variant: 'secondary', onClick: () => backup()});
  const loadBtn = Button({label: 'Load backup…', variant: 'danger', onClick: () => fileInput.click()});
  const fileInput = h('input', {type: 'file', accept: '.gz,.jsonl.gz,application/gzip', hidden: true, onChange: () => loadFile()});
  const el = h('section', {}, h('h1', {text: 'Overview & collector'}),
    Card({title: 'Overview'}, overview),
    Card({title: 'Collector'}, status, h('div', {class: 'toolbar'}, toggle),
      Note('The collector fetches quotes for every enabled watchlist row. Interval and history retention are set in Admin > Settings.')),
    Card({title: 'Database'}, dbStatus, h('div', {class: 'toolbar'}, cleanBtn, backupBtn, loadBtn, fileInput),
      Note('Clean up resets the database to the state of a first start: no exchanges, accounts, pairs, watchlists, settings, reports or prices, only the user admin. Backup downloads everything, API credentials included in plain text, and password hashes, so keep the file private. Sessions are not included. Load replaces the whole database with a backup file made by the same app version.')),
    Card({title: 'Exchange adapters'}, adapters, Note('An exchange needs an adapter in backend/engine/exchanges/ before pairs can use it.')));

  async function loadState() {
    const s = await api.state();
    render(status, s.collecting ? h('span', {class: 'pos', text: `● collecting every ${s.interval_s}s`}) : h('span', {class: 'neg', text: '● collector is off'}),
      ` · ${s.runs} runs${s.took_s != null ? `, last ${s.took_s}s` : ''}`);
    setLabel(toggle, s.collecting ? 'Stop collecting' : 'Start collecting'); setVariant(toggle, s.collecting ? 'danger' : 'primary');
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

  async function loadDb() {
    const d = await api.database.info(), rows = Object.values(d.rows).reduce((a, b) => a + b, 0);
    render(dbStatus, `${d.engine} · ${fmtBytes(d.size_bytes)} · ${rows.toLocaleString()} rows (${d.rows.quote_history.toLocaleString()} price history)`);
  }
  async function cleanUp() {
    const r = (await api.database.info()).rows, n = k => (r[k] ?? 0).toLocaleString();
    const msg = `Reset the database to the state of a first start?\n\nThis deletes ALL of it: ${n('exchanges')} exchange(s), ${n('accounts')} account(s) with their credentials, ${n('pairs')} pair(s) with ${n('pair_markets')} market(s), ${n('watchlist')} watchlist row(s), ${n('reports')} report(s), ${n('quote_history')} price history row(s), all saved settings, and every user except 'admin' (which is created again with a new password: ADMIN_PASSWORD from the environment, else a random one shown once). Everybody is logged out.\n\nThis cannot be undone. Make a Backup first if you may need any of it.`;
    if (!await askConfirm(msg, 'Delete everything')) return;
    const ok = await whileBusy(cleanBtn, () => act(() => api.database.cleanup(), 'Database reset'), 'Cleaning…');
    if (ok) {
      if (ok.admin_password) await askConfirm(`Everybody is logged out. The administrator 'admin' has a new one-time password. Write it down, it is not shown again:\n\n${ok.admin_password}\n\nIt must be changed at the next login.`, 'I wrote it down');
      await loadSettings(); setTimeout(() => location.reload(), ok.admin_password ? 0 : 1200);
    }
  }
  function backup() {
    const a = h('a', {href: api.database.backupUrl}); document.body.append(a); a.click(); a.remove();
    toast('Backup download started. The file contains API credentials in plain text and password hashes.');
  }
  async function loadFile() {
    const file = fileInput.files[0]; fileInput.value = ''; if (!file) return;
    if (!await askConfirm(`Replace the WHOLE database with "${file.name}" (${fmtBytes(file.size)})?\n\nEvery user, exchange, account, pair, watchlist, setting, report and price in the database now is deleted and replaced by the file's content. If the file is damaged nothing is changed. Make a Backup first if you may need the current data.`, 'Load backup')) return;
    const ok = await whileBusy(loadBtn, () => act(() => api.database.load(file), 'Backup loaded'), 'Loading…');
    if (ok) { await loadSettings(); setTimeout(() => location.reload(), 1200); }
  }

  async function toggleCollector() {
    const on = toggle.textContent.startsWith('Start');
    await act(() => api.collector.set(on), on ? 'Collecting' : 'Stopped'); loadState();
  }

  const fail = e => toast(e.message, 'bad');
  return {
    id: 'general', label: 'Overview & collector', el,
    show() { life.stop(); loadState().catch(fail); loadOverview().catch(fail); loadDb().catch(fail); life.every(() => ms('ui.poll_s'), () => { if (!document.hidden) loadState().catch(() => {}); }); },
    hide() { life.stop(); },
  };
}
