import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Badge } from '../../../components/badge.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { askConfirm } from '../../../components/dialog.js';
import { showTable } from '../../../components/data-table.js';
import { StatsRow } from '../../../components/stats.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { FeedState } from '../../../components/feed-state.js';
import { loadSettings } from '../../../core/settings.js';
import { fmtBytes } from '../../../core/format.js';

/** Overview counts, collector on/off, exchange adapter status. Interval and retention live in Admin > Settings. */
export class GeneralView extends View {
  constructor() {
    super({id: 'general', label: S.nav.tabs.admin.general});
    const life = this.life;
  const status = h('p', {class: 'mut'}), overview = h('div'), adapters = h('div');
  const toggle = Button({label: S.admin.general.btn.startCollecting, onClick: toggleCollector});
  const dbStatus = h('p', {class: 'mut'}), schedText = h('p', {class: 'mut'}), schedTable = h('div'), schedStatus = h('div', {}, schedText, schedTable);
  const feedStatus = h('div'), feedBtn = Button({label: S.admin.general.btn.startFeeds, onClick: toggleFeeds});
  const cleanBtn = Button({label: S.admin.general.btn.cleanUp, variant: 'secondary', onClick: () => cleanUp()});
  const backupBtn = Button({label: S.admin.general.btn.backup, variant: 'secondary', onClick: () => backup()});
  const loadBtn = Button({label: S.admin.general.btn.loadBackup, variant: 'danger', onClick: () => fileInput.click()});
  const fileInput = h('input', {type: 'file', accept: '.gz,.jsonl.gz,application/gzip', hidden: true, onChange: () => loadFile()});
  const el = h('section', {}, h('h1', {text: S.nav.tabs.admin.general}),
    Card({title: S.admin.general.title.overview}, overview),
    Card({title: S.admin.general.title.collector}, status, h('div', {class: 'toolbar'}, toggle),
      Note(S.admin.general.note.collector)),
    Card({title: S.admin.general.title.scheduler}, schedStatus, Note(S.admin.general.note.scheduler)),
    Card({title: S.admin.general.title.liveFeeds}, h('div', {class: 'toolbar'}, feedBtn), feedStatus,
      Note(S.admin.general.note.feeds)),
    Card({title: S.admin.general.title.database}, dbStatus, h('div', {class: 'toolbar'}, cleanBtn, backupBtn, loadBtn, fileInput),
      Note(S.admin.general.note.database)),
    Card({title: S.admin.general.title.adapters}, adapters, Note(S.admin.general.note.adapters)));

  function showState(s) {
    render(status, s.collecting ? h('span', {class: 'pos', text: fill(S.admin.general.msg.collectingEvery, {s: s.interval_s})}) : h('span', {class: 'neg', text: S.admin.general.msg.collectorOff}),
      s.took_s != null ? fill(S.admin.general.msg.runsLast, {runs: s.runs, s: s.took_s}) : fill(S.admin.general.msg.runs, {runs: s.runs}));
    setLabel(toggle, s.collecting ? S.admin.general.btn.stopCollecting : S.admin.general.btn.startCollecting); setVariant(toggle, s.collecting ? 'danger' : 'primary');
    showFeeds(s); showScheduler(s);
  }

  function showScheduler(s) {
    const q = s.scheduler;
    if (!q) { schedText.textContent = S.admin.general.msg.noData; schedTable.replaceChildren(); return; }
    schedText.textContent = fill(S.admin.general.msg.schedSummary, {markets: q.markets, streaming: q.streaming, rest: q.rest, queued: q.queued, deferred: q.deferred, oldest: q.oldest_age_s != null ? q.oldest_age_s + 's' : '–', never: q.never_fetched, overruns: s.overruns ?? 0});
    showTable(schedTable, {rows: Object.entries(q.venues).map(([name, v]) => ({id: name, name, ...v})), empty: S.admin.general.empty.noRequests, columns: [
      {label: S.common.label.exchange, key: 'name', align: 'left'}, {label: S.admin.general.col.requestsUsed, key: 'used'}, {label: S.admin.general.col.budgetLeft, render: v => v.left ?? S.admin.general.msg.unlimited}]});
  }

  function showFeeds(s) {
    const f = s.feeds ?? {enabled: false, exchanges: {}};
    setLabel(feedBtn, f.enabled ? S.admin.general.btn.stopFeeds : S.admin.general.btn.startFeeds); setVariant(feedBtn, f.enabled ? 'danger' : 'primary');
    const age = c => c.last_message_ms ? fill(S.admin.general.msg.ago, {s: Math.max(0, Math.round((s.now - c.last_message_ms) / 1000))}) : '–';
    showTable(feedStatus, {rows: Object.entries(f.exchanges).map(([name, x]) => ({id: name, name, ...x})), empty: S.admin.general.empty.noExchanges, columns: [
      {label: S.common.label.exchange, key: 'name', align: 'left'}, {label: S.admin.general.col.state, render: x => FeedState(x.name, x.state, x.reason)},
      {label: S.admin.general.col.streaming, render: x => fill(S.admin.general.msg.streamingOf, {n: x.streaming, total: x.markets})}, {label: S.admin.general.col.capped, key: 'capped'},
      {label: S.admin.general.col.connections, render: x => x.connections.length}, {label: S.admin.general.col.reconnects, render: x => x.connections.reduce((n, c) => n + c.reconnects, 0)},
      {label: S.admin.general.col.lastMessage, render: x => x.connections.length ? age(x.connections.reduce((a, c) => (c.last_message_ms ?? 0) > (a.last_message_ms ?? 0) ? c : a)) : '–'},
      {label: S.admin.general.col.error, align: 'left', render: x => h('span', {class: 'neg', text: x.connections.find(c => c.error)?.error ?? ''})},
    ]});

  }

  async function loadOverview() {
    const [users, exchanges, accounts, pairs] = await Promise.all([api.users.list(), api.exchanges.list(), api.accounts.list(null), api.pairs.list()]);
    render(overview, StatsRow([
      {label: S.common.label.users, value: users.length}, {label: S.common.label.exchanges, value: exchanges.length}, {label: S.common.label.accounts, value: accounts.length}, {label: S.common.label.pairs, value: pairs.length},
      {label: S.common.label.markets, value: pairs.reduce((n, p) => n + p.markets.length, 0)}]));
    showTable(adapters, {rows: exchanges, empty: S.admin.general.empty.noExchanges, columns: [
      {label: S.common.label.exchange, key: 'name', align: 'left'}, {label: S.common.label.kind, key: 'kind'},
      {label: S.admin.general.col.adapter, render: e => Badge(e.fetcher ? S.admin.general.badge.ready : S.admin.general.badge.missing, e.fetcher ? 'ok' : 'bad')},
      {label: S.common.label.enabled, render: e => e.enabled ? S.admin.general.msg.yes : S.admin.general.msg.no}, {label: S.common.label.markets, key: 'markets_count'}]});

  }

  async function loadDb() {
    const d = await api.database.info(), rows = Object.values(d.rows).reduce((a, b) => a + b, 0);
    render(dbStatus, fill(d.connections ? S.admin.general.msg.dbConnections : S.admin.general.msg.db, {engine: d.engine, size: fmtBytes(d.size_bytes), rows: rows.toLocaleString(), history: d.rows.quote_history.toLocaleString(), used: d.connections?.used, limit: d.connections?.limit}));
  }
  async function cleanUp() {
    const r = (await api.database.info()).rows, n = k => (r[k] ?? 0).toLocaleString();
    const msg = fill(S.admin.general.confirm.cleanUp, {exchanges: n('exchanges'), accounts: n('accounts'), pairs: n('pairs'), pairMarkets: n('pair_markets'), watchlist: n('watchlist'), reports: n('reports'), history: n('quote_history')});
    if (!await askConfirm(msg, S.admin.general.title.deleteEverything)) return;
    const ok = await whileBusy(cleanBtn, () => act(() => api.database.cleanup(), S.admin.general.msg.dbReset), S.admin.general.msg.cleaning);
    if (ok) {
      if (ok.admin_password) await askConfirm(fill(S.admin.general.confirm.adminPassword, {password: ok.admin_password}), S.admin.general.title.wroteItDown);
      await loadSettings(); setTimeout(() => location.reload(), ok.admin_password ? 0 : 1200);
    }
  }
  function backup() {
    const a = h('a', {href: api.database.backupUrl}); document.body.append(a); a.click(); a.remove();
    toast(S.admin.general.msg.backupStarted);
  }
  async function loadFile() {
    const file = fileInput.files[0]; fileInput.value = ''; if (!file) return;
    if (!await askConfirm(fill(S.admin.general.confirm.loadFile, {name: file.name, size: fmtBytes(file.size)}), S.admin.general.title.loadBackup)) return;
    const ok = await whileBusy(loadBtn, () => act(() => api.database.load(file), S.admin.general.msg.backupLoaded), S.admin.general.msg.loading);
    if (ok) { await loadSettings(); setTimeout(() => location.reload(), 1200); }
  }

  async function toggleFeeds() {
    const on = feedBtn.textContent.startsWith(S.admin.general.btn.startFeeds);
    await act(() => api.feeds.set(on), on ? S.admin.general.msg.feedsOn : S.admin.general.msg.feedsOff);
  }

  async function toggleCollector() {
    const on = toggle.textContent.startsWith(S.admin.general.btn.startCollecting);
    await act(() => api.collector.set(on), on ? S.admin.general.msg.collecting : S.admin.general.msg.stopped);
  }

  const fail = e => toast(e.message, 'bad');
    this.el = el;
    this.onShow = () => {
      life.live('state', {}, showState); loadOverview().catch(fail); loadDb().catch(fail);
      life.changed(['users', 'exchanges', 'accounts', 'pairs', 'markets'], () => loadOverview().catch(() => {}));      // the counts follow edits made anywhere
      life.changed(['database', 'refresh', 'collector'], () => loadDb().catch(() => {}));
    };
  }
}
