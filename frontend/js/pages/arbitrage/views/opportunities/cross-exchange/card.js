import { Badge } from '../../../../../components/primitives/badge.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { openModal } from '../../../../../components/feedback/dialog.js';
import { OpportunityCard } from '../opportunity-card.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtPx, polish } from '../../../../../common/format/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';

/** Age of a quote in seconds. `now` is the SERVER clock as of the last push plus the time since it arrived (no skew against this computer's clock). */
const ageSeconds = (m, now) => m.fetched_at ? Math.max(0, Math.round((now - m.fetched_at) / 1000)) : null;
/** `max` = the limit the BACKEND applied to this market (its DEX's own Max quote age, else the global one; 0 = none), sent with every market: no quote yet, or older than that, is shown grey and left out of the gaps. */
const isStale = (age, max) => age == null || (max > 0 && age > max);
const ageText = (age, max) => age == null ? S.messages.dashboard.msg.noData : age + 's' + (isStale(age, max) ? S.messages.dashboard.msg.notUsed : '');

/** `dex`: some market on the page is a DEX, so every card gets the DEX columns and the cards keep lining up. */
const marketOpts = (w, now, dex) => ({class: 'table--nowrap table--fixed', minWidth: dex ? DimensionLiterals.TABLE.crossMarkets.minWidthDex : DimensionLiterals.TABLE.crossMarkets.minWidth,
  rows: w.markets, empty: S.empty.dashboard.empty.markets,
  rowClass: m => isStale(ageSeconds(m, now), m.max_age_s) ? 'stale' : '',
  columns: [
    {label: S.titles.dashboard.col.market, align: 'left', render: m => polish(m.label)}, {label: S.titles.dashboard.col.bid, width: DimensionLiterals.TABLE.crossMarkets.bid, render: m => fmtPx(m.bid)}, {label: S.titles.dashboard.col.ask, width: DimensionLiterals.TABLE.crossMarkets.ask, render: m => fmtPx(m.ask)},
    {label: S.titles.dashboard.col.bidSize, width: DimensionLiterals.TABLE.crossMarkets.bidSize, render: m => fmt(m.bid_depth, 4)}, {label: S.titles.dashboard.col.askSize, width: DimensionLiterals.TABLE.crossMarkets.askSize, render: m => fmt(m.ask_depth, 4)}, {label: S.titles.dashboard.col.feeBps, width: DimensionLiterals.TABLE.crossMarkets.feeBps, render: m => fmt(m.fee_taker_bps, 1)},
    ...(dex ? [
      {label: S.titles.dashboard.col.route, width: DimensionLiterals.TABLE.crossMarkets.route, align: 'left', render: m => m.market_type === 'dex' ? (m.route ?? S.labels.core.format.none) : ''},
      {label: S.titles.dashboard.col.impactBps, width: DimensionLiterals.TABLE.crossMarkets.impactBps, render: m => m.market_type === 'dex' && m.impact_bps != null ? fmt(m.impact_bps, 1) : ''},
      {label: S.titles.dashboard.col.gasBps, width: DimensionLiterals.TABLE.crossMarkets.gasBps, render: m => m.market_type === 'dex' ? fmt(m.gas_bps ?? 0, 2) : ''}] : []),
    {label: S.titles.dashboard.col.age, width: DimensionLiterals.TABLE.crossMarkets.age, render: m => h('span', {class: 'age', 'data-fetched': m.fetched_at ?? '', 'data-max': m.max_age_s ?? 0, text: ageText(ageSeconds(m, now), m.max_age_s)})},
  ]});

const routeOpts = w => ({class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.crossRoutes.minWidth,
  rows: w.routes.slice(0, 6), empty: S.empty.dashboard.empty.routes, rowClass: r => r.alert ? 'alert-row' : '',
  columns: [
    {label: S.titles.dashboard.col.buy, render: r => fill(S.messages.dashboard.msg.buyRoute, {coin: polish(r.buy)}), align: 'left'}, {label: S.titles.dashboard.col.sell, render: r => fill(S.messages.dashboard.msg.sellRoute, {coin: polish(r.sell)}), align: 'left'},
    {label: S.titles.dashboard.col.grossBps, width: DimensionLiterals.TABLE.crossRoutes.grossBps, render: r => fmt(r.gross_bps, 1)},
    {label: S.titles.dashboard.col.netBps, width: DimensionLiterals.TABLE.crossRoutes.netBps, render: r => fmt(r.net_bps, 1), cellClass: r => r.net_bps >= 0 ? 'pos' : 'neg'},
    {label: S.titles.dashboard.col.coins, width: DimensionLiterals.TABLE.crossRoutes.coins, render: r => fmt(r.coins, 4)},
  ]});

const routeLabel = r => `${fill(S.messages.dashboard.msg.buyRoute, {coin: polish(r.buy)})} → ${fill(S.messages.dashboard.msg.sellRoute, {coin: polish(r.sell)})}`;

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
    this.setHeader(w.pair, w.enabled ? null : [' ', Badge(S.badges.dashboard.badge.paused)]);        // compact: title (and paused) only
    this.setSummary(null);
    const routes = (w.routes ?? []).slice(0, 5);
    render(this.mini, ...(routes.length
      ? routes.map(r => h('div', {class: 'opp-mini__row', title: routeLabel(r)},
          h('span', {class: 'opp-mini__path', text: routeLabel(r)}),
          h('span', {class: `opp-mini__net ${r.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.labels.common.unit.bps, {value: fmt(r.net_bps, 1)})})))
      : [h('span', {class: 'mut', text: S.empty.dashboard.empty.routes})]));
  }

  detail() {
    if (!this.data) return;
    const {w, now, dex} = this.data;
    const markets = h('div'), routes = h('div');
    showTable(markets, marketOpts(w, now, dex));
    showTable(routes, routeOpts(w));
    openModal({title: w.pair, content: h('div', {},
      h('p', {class: 'mut', text: fill(S.messages.dashboard.msg.alertAt, {bps: fmt(w.min_gap_bps, 1)})}),
      h('h3', {text: S.labels.common.label.markets}), markets,
      h('h3', {text: S.texts.opportunities.detail.routes}), routes)});
  }

  /** No age column on the compact card; kept for the base class contract. */
  tick() {}
}
