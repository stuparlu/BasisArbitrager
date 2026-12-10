import { Badge } from '../../../../../components/primitives/badge.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { openModal } from '../../../../../components/feedback/dialog.js';
import { OpportunityCard } from '../opportunity-card.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtPx, title, route } from '../../../../../common/format/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import {IconLiterals} from '../../../../../common/literals/icons/IconLiterals.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';
import { drawMarkets, refreshAges } from '../markets-table.js';

const legsText = x => (x.legs ?? []).map(l => `${l.market} ${l.side} ${fmtPx(l.price)}`).join(IconLiterals.SEPARATOR);
const rowsOf = r => r?.directions ?? r?.hits ?? [];                 // both ways round the loop, best first (a loop earns at most one way)
const sign = x => x.net_bps >= 0 ? 'pos' : 'neg';                   // green when positive, red when negative — below the level is not grey
const detailOpts = r => ({class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.triangularHits.minWidth, rows: rowsOf(r), empty: S.empty.triangular.empty.hits, columns: [
  {label: S.titles.triangular.col.path, key: 'path', align: 'left', cellClass: sign},
  {label: S.titles.triangular.col.netBps, width: DimensionLiterals.TABLE.triangularHits.netBps, render: x => fmt(x.net_bps, 2), cellClass: sign},
  {label: S.titles.triangular.col.grossBps, width: DimensionLiterals.TABLE.triangularHits.grossBps, render: x => fmt(x.gross_bps, 2)},
  {label: S.titles.triangular.col.size, width: DimensionLiterals.TABLE.triangularHits.size, render: x => x.size == null ? S.labels.core.format.none : fill(S.labels.common.unit.amount, {value: fmt(x.size, 4), asset: x.start})},
  {label: S.titles.triangular.col.profit, width: DimensionLiterals.TABLE.triangularHits.profit, render: x => x.profit == null ? S.labels.core.format.none : fill(S.labels.common.unit.amount, {value: fmt(x.profit, 4), asset: x.start})},
  {label: S.titles.triangular.col.legs, align: 'left', render: x => h('span', {class: 'ellipsis', title: legsText(x), text: legsText(x)})},
  {label: S.titles.triangular.col.lasted, width: DimensionLiterals.TABLE.triangularHits.lasted, render: x => fill(S.labels.common.unit.seconds, {value: x.lasted_s ?? 0})},
]});

/** One triangular opportunity: a compact card (title + triangle net bps) that opens the three legs, their quotes and every hit in a detail modal.
 *  The modal is LIVE: a push patches the legs table, the token line, the summary and the hits table in place, and the Age column counts on. */
export class TriangularOpportunityCard extends OpportunityCard {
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

  update(w, {now} = {}) {
    this.data = {w, now: now ?? w.result?.ts ?? null};
    this.setEnabled(w.enabled);
    this.setHeader([title(w.exchange), route(w.markets)].filter(Boolean).join(IconLiterals.SEPARATOR), w.enabled ? null : [' ', Badge(S.badges.triangular.status.paused)]);        // compact: title (and paused) only
    this.setSummary(null);
    const r = w.result;
    const rows = rowsOf(r).slice(0, 5);
    const best = !rows.length && r?.best ? {path: r.best.path, net_bps: r.best.net_bps} : null;
    render(this.mini, ...(rows.length
      ? rows.map(x => h('div', {class: `opp-mini__row ${sign(x)}`, title: x.path},
          h('span', {class: 'opp-mini__path', text: x.path}),
          h('span', {class: `opp-mini__net ${sign(x)}`, text: fill(S.labels.common.unit.bps, {value: fmt(x.net_bps, 2)})})))
      : best
        ? [h('div', {class: `opp-mini__row ${sign(best)}`, title: best.path},
            h('span', {class: 'opp-mini__path', text: best.path}),
            h('span', {class: `opp-mini__net ${sign(best)}`, text: fill(S.labels.common.unit.bps, {value: fmt(best.net_bps, 2)})}))]
        : [h('span', {class: r?.error ? 'neg' : 'mut', text: r?.error ?? S.empty.triangular.empty.hits})]));
    this.refreshDetail();
  }

  detail() {
    if (!this.data) return;
    const {w} = this.data;
    this.detailHosts = {markets: h('div'), tokens: h('p', {class: 'mut'}), addresses: h('div', {class: 'mut'}), summary: h('p'), hits: h('div')};
    openModal({title: title(w.exchange), content: h('div', {},
      h('h3', {text: S.labels.common.label.markets}), this.detailHosts.markets,
      this.detailHosts.tokens, this.detailHosts.addresses, this.detailHosts.summary,
      h('h3', {text: S.labels.common.label.hits}), this.detailHosts.hits),
      onClose: () => { this.detailHosts = null; }});
    this.refreshDetail();
  }

  /** Patch the open modal from the latest push (no-op when it is closed). */
  refreshDetail() {
    const hosts = this.detailHosts;
    if (!hosts || !this.data) return;
    const {w, now} = this.data, r = w.result, markets = w.markets ?? [];
    const withAddresses = markets.filter(m => m.addresses);                          // a DEX market is named by its tokens: show both
    drawMarkets(hosts.markets, markets, {now, dex: markets.some(m => m.market_type === 'dex')});
    render(hosts.tokens, markets.map(m => m.label).join(IconLiterals.ARROW) + IconLiterals.SEPARATOR + fill(S.texts.opportunities.detail.threshold, {bps: fmt(w.min_net_bps, 2)}));
    render(hosts.addresses, ...withAddresses.map(m => h('div', {text: `${m.label}${IconLiterals.SEPARATOR}${m.addresses}`})));
    hosts.addresses.hidden = !withAddresses.length;
    hosts.summary.className = r?.error ? 'neg' : 'mut';
    render(hosts.summary, r?.error ? r.error : fill(S.messages.triangular.msg.cardSummary, {found: r?.hit_count ?? 0, priced: r?.checked ?? 0, stale: r?.stale ?? 0, best: r?.best ? fmt(r.best.net_bps, 2) : S.labels.core.format.none}));
    showTable(hosts.hits, detailOpts(r));
  }

  /** The Age column counts on from the last scan. */
  tick(now) { if (this.detailHosts) refreshAges(this.detailHosts.markets, now); }
}
