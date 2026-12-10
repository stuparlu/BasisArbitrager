import { showTable } from '../../../../components/display/data-table.js';
import { h } from '../../../../core/dom/build.js';
import { fmt, fmtPx, polish } from '../../../../common/format/index.js';
import { S } from '../../../../common/literals/index.js';
import { DimensionLiterals } from '../../../../common/literals/dimensions/DimensionLiterals.js';

/** Age of a quote in seconds. `now` is the SERVER clock as of the last push plus the time since it arrived (no skew against this computer's clock). */
const ageSeconds = (m, now) => m.fetched_at ? Math.max(0, Math.round((now - m.fetched_at) / 1000)) : null;
/** `max` = the limit the BACKEND applied to this market (its DEX's own Max quote age, else the global one; 0 = none), sent with every market: no quote yet, or older than that, is shown grey and left out of the gaps. */
const isStale = (age, max) => age == null || (max > 0 && age > max);
const ageText = (age, max) => age == null ? S.messages.dashboard.msg.noData : age + 's' + (isStale(age, max) ? S.messages.dashboard.msg.notUsed : '');

/** The markets table of a detail modal: one row per market with both sides of its book. `dex` = some market on the page is a DEX, so every
 *  modal gets the DEX columns and the tables keep lining up. Both opportunity types send exactly these keys (a triangular leg too), so the
 *  cross-exchange and triangular modals share this one table. */
export const marketOpts = (rows, now, dex) => ({class: 'table--nowrap table--fixed', minWidth: dex ? DimensionLiterals.TABLE.crossMarkets.minWidthDex : DimensionLiterals.TABLE.crossMarkets.minWidth,
  rows, empty: S.empty.dashboard.empty.markets,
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

/** Draw (or, on the next push, patch in place) a modal's markets table. */
export const drawMarkets = (host, rows, {now = null, dex = false} = {}) => showTable(host, marketOpts(rows ?? [], now, dex));

/** Let the Age column count on between two pushes, without redrawing the table (keeps its scroll). */
export function refreshAges(host, now) {
  if (now == null) return;
  for (const el of host.querySelectorAll('span.age[data-fetched]')) {
    const age = ageSeconds({fetched_at: +el.dataset.fetched || null}, now), max = +el.dataset.max || 0;
    el.textContent = ageText(age, max);
    const row = el.closest('tr');
    if (row) row.classList.toggle('stale', isStale(age, max));
  }
}
