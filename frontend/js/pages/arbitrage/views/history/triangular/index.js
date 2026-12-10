import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { Button } from '../../../../../components/primitives/button.js';
import { Card, Note } from '../../../../../components/primitives/card.js';
import { showTable } from '../../../../../components/display/data-table.js';
import { SelectField } from '../../../../../components/inputs/fields/index.js';
import { Form } from '../../../../../components/inputs/form.js';
import { toast } from '../../../../../components/feedback/toast.js';
import { h, render } from '../../../../../core/dom/build.js';
import { fmt, fmtDateTime, title, route } from '../../../../../common/format/index.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import {IconLiterals} from '../../../../../common/literals/icons/IconLiterals.js';
import {VocabularyLiterals} from '../../../../../common/literals/vocabulary/VocabularyLiterals.js';
import {DimensionLiterals} from '../../../../../common/literals/dimensions/DimensionLiterals.js';

const TRI_WINDOWS = [{value: 60, label: S.labels.triangular.period.hour}, {value: 360, label: S.labels.triangular.period.hours6},
  {value: 1440, label: S.labels.triangular.period.hours24}, {value: 10080, label: S.labels.triangular.period.days7}];
const triLabel = w => [title(w.exchange), route(w.markets)].filter(Boolean).join(IconLiterals.SEPARATOR);

/** The Triangular subtab of History: the stored history of one triangular opportunity — the triangles and the windows they were
 *  available in, derived from the legs' quote history. Refreshed on every finished collector cycle (the `state` push). */
export class TriangularHistoryView extends View {
  constructor() {
    super({id: RouteLiterals.SUBTABS.triangular, label: S.titles.nav.tabs.arbitrage.triangular});
    const life = this.life;
    let triWatches = [], lastRun = null;

    const triWatch = new SelectField({label: S.labels.triangular.label.watch, placeholder: S.placeholders.common.choose}).onChange(() => loadTri().catch(fail));
    const triSpan = new SelectField({label: S.labels.common.label.period, options: TRI_WINDOWS, value: 1440});
    const triForm = Form({onSubmit: () => loadTri().catch(fail)}, triWatch.el, triSpan.el, Button({label: S.buttons.triangular.btn.showHistory, variant: 'secondary', submit: true}));
    const triInfo = h('p', {class: 'mut'}), triHost = h('div'), triWinHost = h('div');
    const el = h('div', {}, Card({title: S.titles.triangular.title.history}, triForm, triInfo, triHost, triWinHost, Note(S.notes.triangular.note.history)));

    const fail = e => toast(e.message, 'bad');

    async function load() {
      triWatches = await api.triangular.list(session.activeId);
      triWatch.setOptions(triWatches.length ? triWatches.map(w => ({value: w.id, label: triLabel(w)})) : [{value: '', label: S.empty.triangular.empty.watches}]);
      await loadTri();
    }

    async function loadTri() {
      if (triWatch.number == null) { triInfo.textContent = S.messages.triangular.msg.chooseWatch; render(triHost); render(triWinHost); return; }
      let d; try { d = await api.triangular.history(triWatch.number, triSpan.number ?? 1440); } catch (e) { toast(e.message, 'bad'); return; }
      triInfo.textContent = fill(d.samples ? S.messages.triangular.msg.histInfo : S.messages.triangular.msg.histInfoEmpty, {samples: d.samples, markets: d.markets});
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

    /** Every finished collector cycle (state topic) means new history for the legs: reload the tables. */
    async function onState(s) {
      if (s.last_run_ms === lastRun) return;
      lastRun = s.last_run_ms;
      await loadTri().catch(() => {});
    }

    this.el = el;
    this.onShow = async () => {
      lastRun = null;
      life.live(VocabularyLiterals.TOPICS.state, {}, onState);
      try { await load(); } catch (e) { fail(e); }
    };
  }
}
