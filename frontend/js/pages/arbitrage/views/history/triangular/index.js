import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { Card, Note } from '../../../../../components/primitives/card.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { toast } from '../../../../../components/feedback/toast.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtDateTime, title, route } from '../../../../../common/format/index.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import {IconLiterals} from '../../../../../common/literals/icons/IconLiterals.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';
import { HistoryPanel } from '../panel.js';

const triLabel = w => [title(w.exchange), route(w.markets)].filter(Boolean).join(IconLiterals.SEPARATOR);

/** The Triangular subtab of History: the SAME price and net-gap charts as Cross-Exchange (one panel, one window, one live follow),
 *  over the three legs of a triangular opportunity, plus the triangles it found and the windows they were available in, derived from
 *  the legs' quote history. Both come from one payload, so the tables redraw with the charts on every cycle. */
export class TriangularHistoryView extends View {
  constructor() {
    super({id: RouteLiterals.SUBTABS.triangular, label: S.titles.nav.tabs.arbitrage.triangular});
    const life = this.life;
    const info = h('p', {class: 'mut'}), triHost = h('div'), triWinHost = h('div');

    const panel = new HistoryPanel({source: range => api.triangular.history(panel.value, range), onData: drawTables});
    const tables = Card({title: S.titles.triangular.title.history}, info, triHost, triWinHost, Note(S.notes.triangular.note.history));

    /** The payload carries the series the charts read AND the triangles/windows tables; null = no opportunity selected. */
    function drawTables(d) {
      if (!d) { info.textContent = S.messages.triangular.msg.chooseWatch; render(triHost); render(triWinHost); return; }
      info.textContent = fill(d.samples ? S.messages.triangular.msg.histInfo : S.messages.triangular.msg.histInfoEmpty, {samples: d.samples, markets: d.markets});
      showTable(triHost, {class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.historyTriangles.minWidth, rows: d.triangles, empty: S.empty.triangular.empty.history, columns: [
        {label: S.titles.triangular.col.path, key: 'path', align: 'left'}, {label: S.titles.triangular.col.legs, align: 'left', render: x => x.legs.join(IconLiterals.SEPARATOR)},
        {label: S.labels.common.label.hits, width: DimensionLiterals.TABLE.historyTriangles.hits, key: 'hits'}, {label: S.titles.triangular.col.bestNetBps, width: DimensionLiterals.TABLE.historyTriangles.bestNetBps, render: x => fmt(x.max_net_bps, 2), cellClass: x => x.hits ? 'pos' : ''},
        {label: S.titles.triangular.col.avgNetBps, width: DimensionLiterals.TABLE.historyTriangles.avgNetBps, render: x => fmt(x.avg_net_bps, 2)}, {label: S.labels.common.label.available, width: DimensionLiterals.TABLE.historyTriangles.available, render: x => fill(S.labels.common.unit.seconds, {value: fmt(x.available_s, 0)})},
        {label: S.titles.triangular.col.longest, width: DimensionLiterals.TABLE.historyTriangles.longest, render: x => fill(S.labels.common.unit.seconds, {value: fmt(x.longest_s, 0)})}, {label: S.labels.common.label.windows, width: DimensionLiterals.TABLE.historyTriangles.windows, render: x => x.windows.length}]});
      const wins = d.triangles.flatMap(x => x.windows.map(w => ({...w, path: x.path}))).sort((a, b) => b.start_ts - a.start_ts);
      showTable(triWinHost, {class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.historyWindows.minWidth, rows: wins, empty: S.empty.triangular.empty.windows, columns: [
        {label: S.titles.triangular.col.path, key: 'path', align: 'left'}, {label: S.labels.common.label.from, width: DimensionLiterals.TABLE.historyWindows.from, render: w => fmtDateTime(w.start_ts)}, {label: S.labels.common.label.to, width: DimensionLiterals.TABLE.historyWindows.to, render: w => fmtDateTime(w.end_ts)},
        {label: S.titles.triangular.col.lasted, width: DimensionLiterals.TABLE.historyWindows.lasted, render: w => fill(S.labels.common.unit.seconds, {value: fmt(w.duration_s, 0)})}, {label: S.titles.triangular.col.bestNetBps, width: DimensionLiterals.TABLE.historyWindows.bestNetBps, render: w => fmt(w.max_net_bps, 2), cellClass: () => 'pos'}]});
    }

    this.el = h('div', {}, panel.el, tables);
    this.onShow = async () => {
      panel.attach(life);
      try {
        const watches = await api.triangular.list(session.activeId);
        panel.setOptions(watches.length ? watches.map(w => ({value: w.id, label: triLabel(w)})) : [{value: '', label: S.empty.triangular.empty.watches}]);
        await panel.load();
      } catch (e) { toast(e.message, 'bad'); }
    };
    this.onHide = () => panel.hide();
  }
}
