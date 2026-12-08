import { Badge } from '../../../components/badge.js';
import { showTable } from '../../../components/data-table.js';
import { openModal } from '../../../components/dialog.js';
import { OpportunityCard } from '../../../components/opportunity-card.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtPx } from '../../../core/format.js';
import { S, fill } from '../../../strings.js';

/** Age of a quote in seconds. `now` is the SERVER clock as of the last push plus the time since it arrived (no skew against this computer's clock). */
const ageSeconds = (m, now) => m.fetched_at ? Math.max(0, Math.round((now - m.fetched_at) / 1000)) : null;
/** `max` = the limit the BACKEND applied to this market (its DEX's own Max quote age, else the global one; 0 = none), sent with every market: no quote yet, or older than that, is shown grey and left out of the gaps. */
const isStale = (age, max) => age == null || (max > 0 && age > max);
const ageText = (age, max) => age == null ? S.dashboard.msg.noData : age + 's' + (isStale(age, max) ? S.dashboard.msg.notUsed : '');

/** `dex`: some market on the page is a DEX, so every card gets the DEX columns and the cards keep lining up. */
const marketOpts = (w, now, dex) => ({class: 'table--nowrap table--fixed', minWidth: dex ? '1180px' : '860px',
  rows: w.markets, empty: S.dashboard.empty.markets,
  rowClass: m => isStale(ageSeconds(m, now), m.max_age_s) ? 'stale' : '',
  columns: [
    {label: S.dashboard.col.market, key: 'label', align: 'left'}, {label: S.dashboard.col.bid, width: '100px', render: m => fmtPx(m.bid)}, {label: S.dashboard.col.ask, width: '100px', render: m => fmtPx(m.ask)},
    {label: S.dashboard.col.bidSize, width: '90px', render: m => fmt(m.bid_depth, 4)}, {label: S.dashboard.col.askSize, width: '90px', render: m => fmt(m.ask_depth, 4)}, {label: S.dashboard.col.feeBps, width: '70px', render: m => fmt(m.fee_taker_bps, 1)},
    ...(dex ? [
      {label: S.dashboard.col.route, width: '190px', align: 'left', render: m => m.market_type === 'dex' ? (m.route ?? '–') : ''},
      {label: S.dashboard.col.impactBps, width: '90px', render: m => m.market_type === 'dex' && m.impact_bps != null ? fmt(m.impact_bps, 1) : ''},
      {label: S.dashboard.col.gasBps, width: '70px', render: m => m.market_type === 'dex' ? fmt(m.gas_bps ?? 0, 2) : ''}] : []),
    {label: S.dashboard.col.source, width: '70px', render: m => h('span', {title: m.source === 'ws' ? S.dashboard.tip.sourceWs : S.dashboard.tip.sourceRest}, Badge(m.source === 'ws' ? S.dashboard.badge.ws : S.dashboard.badge.rest, m.source === 'ws' ? 'ok' : 'neutral'))},
    {label: S.dashboard.col.age, width: '150px', render: m => h('span', {class: 'age', 'data-fetched': m.fetched_at ?? '', 'data-max': m.max_age_s ?? 0, text: ageText(ageSeconds(m, now), m.max_age_s)})},
  ]});

const routeOpts = w => ({class: 'table--nowrap table--fixed', minWidth: '600px',
  rows: w.routes.slice(0, 6), empty: S.dashboard.empty.routes, rowClass: r => r.alert ? 'alert-row' : '',
  columns: [
    {label: S.dashboard.col.buy, render: r => fill(S.dashboard.msg.buyRoute, {coin: r.buy}), align: 'left'}, {label: S.dashboard.col.sell, render: r => fill(S.dashboard.msg.sellRoute, {coin: r.sell}), align: 'left'},
    {label: S.dashboard.col.grossBps, width: '100px', render: r => fmt(r.gross_bps, 1)},
    {label: S.dashboard.col.netBps, width: '100px', render: r => fmt(r.net_bps, 1), cellClass: r => r.net_bps >= 0 ? 'pos' : 'neg'},
    {label: S.dashboard.col.coins, width: '100px', render: r => fmt(r.coins, 4)},
  ]});

const routeLabel = r => `${fill(S.dashboard.msg.buyRoute, {coin: r.buy})} → ${fill(S.dashboard.msg.sellRoute, {coin: r.sell})}`;

/** Cross-exchange opportunity: a compact card (title + route net bps) that opens every market and route in a detail modal. */
export class CrossExchangeOpportunityCard extends OpportunityCard {
  constructor(id) {
    super({id});
    this.data = null;
    this.mini = h('div', {class: 'opp-mini'});
    this.body.append(this.mini);
    this.el.classList.add('card--mini', 'card--click');
    this.el.tabIndex = 0;
    this.el.setAttribute('role', 'button');
    this.el.onclick = () => this.detail();
    this.el.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.detail(); } };
  }

  /** w = one dashboard `watches` row; `dex` = some market on the page is a DEX. */
  update(w, {now, dex} = {}) {
    this.data = {w, now, dex};
    this.setEnabled(w.enabled);
    this.setHeader(w.pair, w.enabled ? null : [' ', Badge(S.dashboard.badge.paused)]);        // compact: title (and paused) only
    this.setSummary(null);
    const routes = (w.routes ?? []).slice(0, 5);
    render(this.mini, ...(routes.length
      ? routes.map(r => h('div', {class: 'opp-mini__row', title: routeLabel(r)},
          h('span', {class: 'opp-mini__path', text: routeLabel(r)}),
          h('span', {class: `opp-mini__net ${r.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.common.unit.bps, {value: fmt(r.net_bps, 1)})})))
      : [h('span', {class: 'mut', text: S.dashboard.empty.routes})]));
  }

  detail() {
    if (!this.data) return;
    const {w, now, dex} = this.data;
    const markets = h('div'), routes = h('div');
    showTable(markets, marketOpts(w, now, dex));
    showTable(routes, routeOpts(w));
    openModal({title: w.pair, content: h('div', {},
      h('p', {class: 'mut', text: fill(S.dashboard.msg.alertAt, {bps: fmt(w.min_gap_bps, 1)})}),
      h('h3', {text: S.common.label.markets}), markets,
      h('h3', {text: S.opportunities.detail.routes}), routes)});
  }

  /** No age column on the compact card; kept for the base class contract. */
  tick() {}
}
