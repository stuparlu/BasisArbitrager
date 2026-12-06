import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button, setLabel, setVariant, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable } from '../../../components/data-table.js';
import { NumberField } from '../../../components/fields/index.js';
import { act } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtPx } from '../../../core/format.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { session } from '../../../core/session.js';
import { setting } from '../../../core/settings.js';

/** Age of a quote in seconds. `now` is the SERVER clock as of the last push plus the time since it arrived (no skew against this computer's clock). */
const ageSeconds = (m, now) => m.fetched_at ? Math.max(0, Math.round((now - m.fetched_at) / 1000)) : null;
const isStale = age => age == null || (setting('collector.max_quote_age_s') > 0 && age > setting('collector.max_quote_age_s'));      // no quote yet, or older than Admin > Settings 'Max quote age': shown grey and left out of the gaps (the backend applies the same limit)
const ageText = age => age == null ? 'no data' : age + 's' + (isStale(age) ? ' · not used' : '');

const marketTable = (w, now) => DataTable({
  rows: w.markets, empty: 'no enabled markets on the watched exchanges',
  rowClass: m => isStale(ageSeconds(m, now)) ? 'stale' : '',
  columns: [
    {label: 'Market', key: 'label', align: 'left'}, {label: 'Bid', render: m => fmtPx(m.bid)}, {label: 'Ask', render: m => fmtPx(m.ask)},
    {label: 'Bid size', render: m => fmt(m.bid_depth, 4)}, {label: 'Ask size', render: m => fmt(m.ask_depth, 4)}, {label: 'Fee bps', render: m => fmt(m.fee_taker_bps, 1)},
    {label: 'Source', render: m => h('span', {title: m.source === 'ws' ? 'live websocket value' : 'fetched over REST by the collector'}, Badge(m.source === 'ws' ? 'ws' : 'rest', m.source === 'ws' ? 'ok' : 'neutral'))},
    {label: 'Age', render: m => h('span', {class: 'age', 'data-fetched': m.fetched_at ?? '', text: ageText(ageSeconds(m, now))})},
  ]});

const routeTable = w => DataTable({
  rows: w.routes.slice(0, 6), empty: 'waiting for quotes', rowClass: r => r.alert ? 'alert-row' : '',
  columns: [
    {label: 'Buy', render: r => 'buy ' + r.buy, align: 'left'}, {label: 'Sell', render: r => 'sell ' + r.sell, align: 'left'},
    {label: 'Gross bps', render: r => fmt(r.gross_bps, 1)},
    {label: 'Net bps', render: r => fmt(r.net_bps, 1), cellClass: r => r.net_bps >= 0 ? 'pos' : 'neg'},
    {label: 'Coins', render: r => fmt(r.coins, 4)},
  ]});

const watchCard = (w, now) => Card({class: w.enabled ? '' : 'stale',
  title: [w.pair, w.enabled ? null : [' ', Badge('paused')], ' ', h('span', {class: 'mut', text: `alert at net ≥ ${fmt(w.min_gap_bps, 1)} bps`}), w.best?.alert ? [' ', Badge('gap', 'ok')] : null]},
  h('div', {class: 'grid2'}, marketTable(w, now), routeTable(w)));

/** Live gaps of the active user's watchlist + collector controls. */
export function createDashboard() {
  const life = lifecycle();
  const collectBtn = Button({label: 'Start collecting', onClick: toggleCollect});
  const interval = new NumberField({label: 'every', suffix: 's', inline: true, min: 5, max: 3600, value: 10}).onChange(saveInterval);
  const refreshBtn = Button({label: 'Refresh now', variant: 'secondary', onClick: () => whileBusy(refreshBtn, async () => { await act(() => api.refresh()); })});
  for (const x of [collectBtn, interval.el, refreshBtn]) x.classList.add('admin-only');          // the collector is run by an administrator
  const info = h('span', {class: 'mut'}), cards = h('div');
  const el = h('section', {}, h('h1', {text: 'Dashboard'}), h('div', {class: 'toolbar'}, collectBtn, interval.el, refreshBtn, info), cards);

  let pushed = null, pushedAt = 0;                                  // the last dashboard message and when it arrived (local clock)
  const serverNow = () => pushed.now + (Date.now() - pushedAt);

  /** One pushed dashboard: the full state of the user's watchlist. */
  function onPush(d) {
    pushed = d; pushedAt = Date.now();
    const s = d.state, now = d.now;
    setLabel(collectBtn, s.collecting ? 'Stop collecting' : 'Start collecting'); setVariant(collectBtn, s.collecting ? 'danger' : 'primary');
    if (document.activeElement !== interval.input) interval.value = s.interval_s;
    const errs = Object.values(s.errors || {});
    const q = s.scheduler;
    render(info, `${s.runs} runs${s.took_s != null ? `, last ${s.took_s}s` : ''}`, q?.oldest_age_s != null ? ` · oldest quote ${q.oldest_age_s}s` : null, q?.deferred ? ` · ${q.deferred} waiting for budget` : null, s.overruns ? ` · ${s.overruns} overrun(s)` : null, errs.length ? [' · ', h('span', {class: 'neg', text: `${errs.length} market error(s): ${errs[0]}`})] : null);
    render(cards, d.watches.length ? d.watches.map(w => watchCard(w, now)) : Card({class: 'mut'}, "Nothing on this user's watchlist yet. Add a pair on the Watchlist page."));
  }

  /** Once a second the Age column counts on from the last push (a quote that stops being refreshed keeps ageing and turns grey). Local timer, no request. */
  function tickAges() {
    if (!pushed) return;
    const now = serverNow();
    for (const span of cards.querySelectorAll('span.age')) {
      const age = ageSeconds({fetched_at: Number(span.dataset.fetched) || null}, now);
      span.textContent = ageText(age); span.closest('tr')?.classList.toggle('stale', isStale(age));
    }
  }
  async function toggleCollect() {
    const on = collectBtn.textContent.startsWith('Start');
    await act(() => (async () => { if (interval.number != null) await api.settings.patch({'collector.interval_s': interval.number}); return api.collector.set(on); })(), on ? 'Collecting' : 'Stopped');
  }
  function saveInterval() { return act(() => api.settings.patch({'collector.interval_s': interval.number}), 'Interval saved'); }

  return {
    id: 'dashboard', label: 'Dashboard', el,
    show() { life.stop(); pushed = null; if (session.activeId != null) life.live('dashboard', {user_id: session.activeId}, onPush); life.every(1000, tickAges); },
    hide() { life.stop(); },
  };
}
