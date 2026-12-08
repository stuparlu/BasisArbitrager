import { Badge } from '../../../components/badge.js';
import { showTable } from '../../../components/data-table.js';
import { openModal } from '../../../components/dialog.js';
import { OpportunityCard } from '../../../components/opportunity-card.js';
import { h, render } from '../../../core/dom.js';
import { fmt, fmtPx } from '../../../core/format.js';
import { S, fill } from '../../../strings.js';

const legsText = x => (x.legs ?? []).map(l => `${l.market} ${l.side} ${fmtPx(l.price)}`).join(' · ');
const detailOpts = r => ({class: 'table--nowrap table--fixed', minWidth: '980px', rows: r?.hits ?? [], empty: S.triangular.empty.hits, columns: [
  {label: S.triangular.col.path, key: 'path', align: 'left'},
  {label: S.triangular.col.netBps, width: '90px', render: x => fmt(x.net_bps, 2), cellClass: x => x.net_bps >= 0 ? 'pos' : 'neg'},
  {label: S.triangular.col.grossBps, width: '90px', render: x => fmt(x.gross_bps, 2)},
  {label: S.triangular.col.size, width: '140px', render: x => x.size == null ? '–' : fill(S.common.unit.amount, {value: fmt(x.size, 4), asset: x.start})},
  {label: S.triangular.col.profit, width: '140px', render: x => x.profit == null ? '–' : fill(S.common.unit.amount, {value: fmt(x.profit, 4), asset: x.start})},
  {label: S.triangular.col.legs, align: 'left', render: x => h('span', {class: 'ellipsis', title: legsText(x), text: legsText(x)})},
  {label: S.triangular.col.lasted, width: '70px', render: x => fill(S.common.unit.seconds, {value: x.lasted_s ?? 0})},
]});

/** One triangular opportunity: a compact card (title + triangle net bps) that opens all hits in a detail modal. */
export class TriangularOpportunityCard extends OpportunityCard {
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

  update(w) {
    this.data = {w};
    this.setEnabled(w.enabled);
    this.setHeader(`${w.exchange}${w.start_asset ? ' · ' + w.start_asset : ''}`, w.enabled ? null : [' ', Badge(S.triangular.status.paused)]);        // compact: title (and paused) only
    this.setSummary(null);
    const r = w.result;
    const hits = (r?.hits ?? []).slice(0, 5);
    const best = !hits.length && r?.best ? {path: r.best.path, net_bps: r.best.net_bps, below: true} : null;
    render(this.mini, ...(hits.length
      ? hits.map(x => h('div', {class: 'opp-mini__row', title: x.path},
          h('span', {class: 'opp-mini__path', text: x.path}),
          h('span', {class: `opp-mini__net ${x.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.common.unit.bps, {value: fmt(x.net_bps, 2)})})))
      : best
        ? [h('div', {class: 'opp-mini__row', title: best.path},
            h('span', {class: 'opp-mini__path', text: best.path}),
            h('span', {class: `opp-mini__net ${best.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.common.unit.bps, {value: fmt(best.net_bps, 2)})}))]
        : [h('span', {class: r?.error ? 'neg' : 'mut', text: r?.error ?? S.triangular.empty.hits})]));
  }

  detail() {
    if (!this.data) return;
    const {w} = this.data, r = w.result, hits = h('div');
    showTable(hits, detailOpts(r));
    openModal({title: w.exchange, content: h('div', {},
      h('p', {class: 'mut', text: (w.markets ?? []).map(m => m.label).join(' → ') + ' · ' + fill(S.opportunities.detail.threshold, {bps: fmt(w.min_net_bps, 2)})}),
      h('p', {class: r?.error ? 'neg' : 'mut', text: r?.error
        ? r.error
        : fill(S.triangular.msg.cardSummary, {found: r?.hit_count ?? 0, priced: r?.checked ?? 0, stale: r?.stale ?? 0, best: r?.best ? fmt(r.best.net_bps, 2) : '–'})}),
      h('h3', {text: S.common.label.hits}), hits)});
  }
}
