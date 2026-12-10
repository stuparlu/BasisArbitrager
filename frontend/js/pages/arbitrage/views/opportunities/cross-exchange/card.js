import { Badge } from '../../../../../components/primitives/badge.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { openModal } from '../../../../../components/feedback/dialog.js';
import { OpportunityCard } from '../opportunity-card.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, polish } from '../../../../../common/format/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { DimensionLiterals } from '../../../../../common/literals/dimensions/DimensionLiterals.js';
import { drawMarkets, refreshAges } from '../markets-table.js';

const routeOpts = w => ({class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.crossRoutes.minWidth,
  rows: w.routes.slice(0, 6), empty: S.empty.dashboard.empty.routes, rowClass: r => r.alert ? 'alert-row' : '',
  columns: [
    {label: S.titles.dashboard.col.buy, render: r => fill(S.messages.dashboard.msg.buyRoute, {coin: polish(r.buy)}), align: 'left'}, {label: S.titles.dashboard.col.sell, render: r => fill(S.messages.dashboard.msg.sellRoute, {coin: polish(r.sell)}), align: 'left'},
    {label: S.titles.dashboard.col.grossBps, width: DimensionLiterals.TABLE.crossRoutes.grossBps, render: r => fmt(r.gross_bps, 1)},
    {label: S.titles.dashboard.col.netBps, width: DimensionLiterals.TABLE.crossRoutes.netBps, render: r => fmt(r.net_bps, 1), cellClass: r => r.net_bps >= 0 ? 'pos' : 'neg'},
    {label: S.titles.dashboard.col.coins, width: DimensionLiterals.TABLE.crossRoutes.coins, render: r => fmt(r.coins, 4)},
  ]});

const routeLabel = r => `${fill(S.messages.dashboard.msg.buyRoute, {coin: polish(r.buy)})} → ${fill(S.messages.dashboard.msg.sellRoute, {coin: polish(r.sell)})}`;

/** Cross-exchange opportunity: a compact card (title + route net bps) that opens every market and route in a detail modal.
 *  The modal is LIVE: a push patches its markets and routes tables in place (scroll kept), and the Age column counts on every second. */
export class CrossExchangeOpportunityCard extends OpportunityCard {
  constructor(id) {
    super({id});
    this.data = null;
    this.detailHosts = null;                        // set while the detail modal is open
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
    this.refreshDetail();
  }

  detail() {
    if (!this.data) return;
    const {w} = this.data;
    this.detailHosts = {markets: h('div'), routes: h('div')};
    openModal({title: w.pair, content: h('div', {},
      h('p', {class: 'mut', text: fill(S.messages.dashboard.msg.alertAt, {bps: fmt(w.min_gap_bps, 1)})}),
      h('h3', {text: S.labels.common.label.markets}), this.detailHosts.markets,
      h('h3', {text: S.texts.opportunities.detail.routes}), this.detailHosts.routes),
      onClose: () => { this.detailHosts = null; }});
    this.refreshDetail();
  }

  /** Patch the open modal from the latest data (no-op when it is closed). */
  refreshDetail() {
    if (!this.detailHosts || !this.data) return;
    const {w, now, dex} = this.data;
    drawMarkets(this.detailHosts.markets, w.markets, {now, dex});
    showTable(this.detailHosts.routes, routeOpts(w));
  }

  /** The Age column counts on from the last push. */
  tick(now) { if (this.detailHosts) refreshAges(this.detailHosts.markets, now); }
}
