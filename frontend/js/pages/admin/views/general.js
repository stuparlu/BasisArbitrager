import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Badge } from '../../../components/primitives/badge.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { askConfirm } from '../../../components/feedback/dialog.js';
import { showTable } from '../../../components/display/data-table.js';
import { StatsRow } from '../../../components/primitives/stats.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { settings } from '../../../core/state/settings.js';
import { fmtBytes, title, kind } from '../../../common/format/index.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {TimeLiterals} from '../../../common/literals/time/TimeLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';

/** Overview counts, collector on/off, exchange adapter status. Interval and retention live in Admin > Settings. */
export class GeneralView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.general, label: S.titles.nav.tabs.admin.general});
    const life = this.life;
  const status = h('p', {class: 'mut'}), overview = h('div'), adapters = h('div');
  const toggle = Button({label: S.buttons.admin.general.btn.startCollecting, onClick: toggleCollector});
  const dbStatus = h('p', {class: 'mut'}), schedText = h('p', {class: 'mut'}), schedTable = h('div'), schedStatus = h('div', {}, schedText, schedTable);
  const cleanBtn = Button({label: S.buttons.admin.general.btn.cleanUp, variant: 'secondary', onClick: () => cleanUp()});
  const backupBtn = Button({label: S.buttons.admin.general.btn.backup, variant: 'secondary', onClick: () => backup()});
  const loadBtn = Button({label: S.buttons.admin.general.btn.loadBackup, variant: 'danger', onClick: () => fileInput.click()});
  const fileInput = h('input', {type: 'file', accept: '.gz,.jsonl.gz,application/gzip', hidden: true, onChange: () => loadFile()});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.general}),
    Card({title: S.titles.admin.general.title.overview}, overview),
    Card({title: S.titles.admin.general.title.collector}, status, h('div', {class: 'toolbar'}, toggle),
      Note(S.notes.admin.general.note.collector)),
    Card({title: S.titles.admin.general.title.scheduler}, schedStatus, Note(S.notes.admin.general.note.scheduler)),
    Card({title: S.titles.admin.general.title.database}, dbStatus, h('div', {class: 'toolbar'}, cleanBtn, backupBtn, loadBtn, fileInput),
      Note(S.notes.admin.general.note.database)),
    Card({title: S.titles.admin.general.title.adapters}, adapters, Note(S.notes.admin.general.note.adapters)));

  function showState(s) {
    render(status, s.collecting ? h('span', {class: 'pos', text: fill(S.messages.admin.general.msg.collectingEvery, {s: s.interval_s})}) : h('span', {class: 'neg', text: S.messages.admin.general.msg.collectorOff}),
      s.took_s != null ? fill(S.messages.admin.general.msg.runsLast, {runs: s.runs, s: s.took_s}) : fill(S.messages.admin.general.msg.runs, {runs: s.runs}));
    setLabel(toggle, s.collecting ? S.buttons.admin.general.btn.stopCollecting : S.buttons.admin.general.btn.startCollecting); setVariant(toggle, s.collecting ? 'danger' : 'primary');
    showScheduler(s);
  }

  function showScheduler(s) {
    const q = s.scheduler;
    if (!q) { schedText.textContent = S.messages.admin.general.msg.noData; schedTable.replaceChildren(); return; }
    schedText.textContent = fill(S.messages.admin.general.msg.schedSummary, {markets: q.markets, rest: q.rest, queued: q.queued, deferred: q.deferred, oldest: q.oldest_age_s != null ? q.oldest_age_s + 's' : S.labels.core.format.none, never: q.never_fetched, overruns: s.overruns ?? 0});
    showTable(schedTable, {rows: Object.entries(q.venues).map(([name, v]) => ({id: name, name, ...v})), empty: S.empty.admin.general.empty.noRequests, columns: [
      {label: S.labels.common.label.exchange, align: 'left', render: e => title(e.name)}, {label: S.titles.admin.general.col.requestsUsed, key: 'used'}, {label: S.titles.admin.general.col.budgetLeft, render: v => v.left ?? S.messages.admin.general.msg.unlimited}]});
  }

  async function loadOverview() {
    const [users, exchanges, accounts, pairs] = await Promise.all([api.users.list(), api.exchanges.list(), api.accounts.list(null), api.pairs.list()]);
    render(overview, StatsRow([
      {label: S.labels.common.label.users, value: users.length}, {label: S.labels.common.label.exchanges, value: exchanges.length}, {label: S.labels.common.label.accounts, value: accounts.length}, {label: S.labels.common.label.pairs, value: pairs.length},
      {label: S.labels.common.label.markets, value: pairs.reduce((n, p) => n + p.markets.length, 0)}]));
    showTable(adapters, {rows: exchanges, empty: S.empty.admin.general.empty.noExchanges, columns: [
      {label: S.labels.common.label.exchange, align: 'left', render: e => title(e.name)}, {label: S.labels.common.label.kind, render: e => kind(e.kind)},
      {label: S.titles.admin.general.col.adapter, render: e => Badge(e.fetcher ? S.badges.admin.general.badge.ready : S.badges.admin.general.badge.missing, e.fetcher ? 'ok' : 'bad')},
      {label: S.labels.common.label.enabled, render: e => e.enabled ? S.messages.admin.general.msg.yes : S.messages.admin.general.msg.no}, {label: S.labels.common.label.markets, key: 'markets_count'}]});

  }

  async function loadDb() {
    const d = await api.database.info(), rows = Object.values(d.rows).reduce((a, b) => a + b, 0);
    render(dbStatus, fill(d.connections ? S.messages.admin.general.msg.dbConnections : S.messages.admin.general.msg.db, {engine: d.engine, size: fmtBytes(d.size_bytes), rows: rows.toLocaleString(), history: d.rows.quote_history.toLocaleString(), used: d.connections?.used, limit: d.connections?.limit}));
  }
  async function cleanUp() {
    const r = (await api.database.info()).rows, n = k => (r[k] ?? 0).toLocaleString();
    const msg = fill(S.messages.admin.general.confirm.cleanUp, {exchanges: n('exchanges'), accounts: n('accounts'), pairs: n('pairs'), pairMarkets: n('pair_markets'), watchlist: n('watchlist'), reports: n('reports'), history: n('quote_history')});
    if (!await askConfirm(msg, S.titles.admin.general.title.deleteEverything)) return;
    const ok = await whileBusy(cleanBtn, () => act(() => api.database.cleanup(), S.messages.admin.general.msg.dbReset), S.messages.admin.general.msg.cleaning);
    if (ok) {
      if (ok.admin_password) await askConfirm(fill(S.messages.admin.general.confirm.adminPassword, {password: ok.admin_password}), S.titles.admin.general.title.wroteItDown);
      await settings.load(); setTimeout(() => location.reload(), ok.admin_password ? TimeLiterals.RELOAD_IMMEDIATE_MS : TimeLiterals.RELOAD_AFTER_ACTION_MS);
    }
  }
  function backup() {
    const a = h('a', {href: api.database.backupUrl}); document.body.append(a); a.click(); a.remove();
    toast(S.messages.admin.general.msg.backupStarted);
  }
  async function loadFile() {
    const file = fileInput.files[0]; fileInput.value = ''; if (!file) return;
    if (!await askConfirm(fill(S.messages.admin.general.confirm.loadFile, {name: file.name, size: fmtBytes(file.size)}), S.titles.admin.general.title.loadBackup)) return;
    const ok = await whileBusy(loadBtn, () => act(() => api.database.load(file), S.messages.admin.general.msg.backupLoaded), S.messages.admin.general.msg.loading);
    if (ok) { await settings.load(); setTimeout(() => location.reload(), TimeLiterals.RELOAD_AFTER_ACTION_MS); }
  }

  async function toggleCollector() {
    const on = toggle.textContent.startsWith(S.buttons.admin.general.btn.startCollecting);
    await act(() => api.collector.set(on), on ? S.messages.admin.general.msg.collecting : S.messages.admin.general.msg.stopped);
  }

  const fail = e => toast(e.message, 'bad');
    this.el = el;
    this.onShow = () => {
      life.live(VocabularyLiterals.TOPICS.state, {}, showState); loadOverview().catch(fail); loadDb().catch(fail);
      life.changed([VocabularyLiterals.CHANGED.users, VocabularyLiterals.CHANGED.exchanges, VocabularyLiterals.CHANGED.accounts, VocabularyLiterals.CHANGED.pairs, VocabularyLiterals.CHANGED.markets], () => loadOverview().catch(() => {}));      // the counts follow edits made anywhere
      life.changed([VocabularyLiterals.CHANGED.database, VocabularyLiterals.CHANGED.refresh, VocabularyLiterals.CHANGED.collector], () => loadDb().catch(() => {}));
    };
  }
}
