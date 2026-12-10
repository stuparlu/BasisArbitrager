import { Badge } from '../../../../../components/primitives/badge.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { openModal } from '../../../../../components/feedback/dialog.js';
import { OpportunityCard } from '../opportunity-card.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtPx, title, route } from '../../../../../common/format/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import {IconLiterals} from '../../../../../common/literals/icons/IconLiterals.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';

const legsText = x => (x.legs ?? []).map(l => `${l.market} ${l.side} ${fmtPx(l.price)}`).join(IconLiterals.SEPARATOR);
const rowsOf = r => r?.directions ?? r?.hits ?? [];                 // both ways round the loop, best first (a loop earns at most one way)
const detailOpts = r => ({class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.triangularHits.minWidth, rows: rowsOf(r), empty: S.empty.triangular.empty.hits, columns: [
  {label: S.titles.triangular.col.path, key: 'path', align: 'left'},
  {label: S.titles.triangular.col.netBps, width: DimensionLiterals.TABLE.triangularHits.netBps, render: x => fmt(x.net_bps, 2), cellClass: x => x.net_bps >= 0 ? 'pos' : 'neg'},
  {label: S.titles.triangular.col.grossBps, width: DimensionLiterals.TABLE.triangularHits.grossBps, render: x => fmt(x.gross_bps, 2)},
  {label: S.titles.triangular.col.size, width: DimensionLiterals.TABLE.triangularHits.size, render: x => x.size == null ? S.labels.core.format.none : fill(S.labels.common.unit.amount, {value: fmt(x.size, 4), asset: x.start})},
  {label: S.titles.triangular.col.profit, width: DimensionLiterals.TABLE.triangularHits.profit, render: x => x.profit == null ? S.labels.core.format.none : fill(S.labels.common.unit.amount, {value: fmt(x.profit, 4), asset: x.start})},
  {label: S.titles.triangular.col.legs, align: 'left', render: x => h('span', {class: 'ellipsis', title: legsText(x), text: legsText(x)})},
  {label: S.titles.triangular.col.lasted, width: DimensionLiterals.TABLE.triangularHits.lasted, render: x => fill(S.labels.common.unit.seconds, {value: x.lasted_s ?? 0})},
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
    this.setHeader([title(w.exchange), route(w.markets)].filter(Boolean).join(IconLiterals.SEPARATOR), w.enabled ? null : [' ', Badge(S.badges.triangular.status.paused)]);        // compact: title (and paused) only
    this.setSummary(null);
    const r = w.result;
    const rows = rowsOf(r).slice(0, 5);
    const best = !rows.length && r?.best ? {path: r.best.path, net_bps: r.best.net_bps} : null;
    render(this.mini, ...(rows.length
      ? rows.map(x => h('div', {class: 'opp-mini__row', title: x.path},
          h('span', {class: 'opp-mini__path', text: x.path}),
          h('span', {class: `opp-mini__net ${x.hit === false ? 'mut' : x.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.labels.common.unit.bps, {value: fmt(x.net_bps, 2)})})))
      : best
        ? [h('div', {class: 'opp-mini__row', title: best.path},
            h('span', {class: 'opp-mini__path', text: best.path}),
            h('span', {class: `opp-mini__net ${best.net_bps >= 0 ? 'pos' : 'neg'}`, text: fill(S.labels.common.unit.bps, {value: fmt(best.net_bps, 2)})}))]
        : [h('span', {class: r?.error ? 'neg' : 'mut', text: r?.error ?? S.empty.triangular.empty.hits})]));
  }

  detail() {
    if (!this.data) return;
    const {w} = this.data, r = w.result, hits = h('div');
    showTable(hits, detailOpts(r));
    const markets = w.markets ?? [], withAddresses = markets.filter(m => m.addresses);      // a DEX market is named by its tokens: show both
    openModal({title: title(w.exchange), content: h('div', {},
      h('p', {class: 'mut', text: markets.map(m => m.label).join(IconLiterals.ARROW) + IconLiterals.SEPARATOR + fill(S.texts.opportunities.detail.threshold, {bps: fmt(w.min_net_bps, 2)})}),
      withAddresses.length ? h('div', {class: 'mut'}, withAddresses.map(m => h('div', {text: `${m.label}${IconLiterals.SEPARATOR}${m.addresses}`}))) : null,
      h('p', {class: r?.error ? 'neg' : 'mut', text: r?.error
        ? r.error
        : fill(S.messages.triangular.msg.cardSummary, {found: r?.hit_count ?? 0, priced: r?.checked ?? 0, stale: r?.stale ?? 0, best: r?.best ? fmt(r.best.net_bps, 2) : S.labels.core.format.none})}),
      h('h3', {text: S.labels.common.label.hits}), hits)});
  }
}
