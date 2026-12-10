import { api } from '../../../../api/index.js';
import { Badge } from '../../../../components/primitives/badge.js';
import { Button } from '../../../../components/primitives/button.js';
import { Card, Note } from '../../../../components/primitives/card.js';
import { showTable } from '../../../../components/display/data-table.js';
import { CheckboxField } from '../../../../components/inputs/fields/index.js';
import { toast } from '../../../../components/feedback/toast.js';
import { h } from '../../../../core/dom/build.js';
import { fmt, fmtDateTime, polish } from '../../../../common/format/index.js';
import { session } from '../../../../core/state/session.js';
import { View } from '../../../../core/view/view.js';
import { S, fill } from '../../../../common/literals/index.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../../common/literals/vocabulary/VocabularyLiterals.js';
import {DimensionLiterals} from '../../../../common/literals/dimensions/DimensionLiterals.js';

const typeText = t => t === 'triangular' ? S.badges.events.type.triangular : S.badges.events.type.cross;

/** The event log: one row per rising edge the collector detected, with the unread counter and a mark-all-seen action. */
export class EventsView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.arbitrage.events, label: S.titles.nav.tabs.arbitrage.events});
    const life = this.life;
    let rows = [], unread = 0;

    const tableHost = h('div');
    const title = h('span');
    const unreadOnly = new CheckboxField({label: S.labels.events.label.unreadOnly}).onChange(() => load());
    const refresh = Button({label: S.buttons.events.btn.refresh, variant: 'secondary', onClick: () => load()});
    const seen = Button({label: S.buttons.events.btn.seen, variant: 'secondary', onClick: markSeen});
    const toolbar = h('div', {class: 'row'}, unreadOnly.el, refresh, seen);
    const el = h('section', {}, h('h1', {}, title), Card({title: S.titles.events.title.list}, toolbar, tableHost, Note(S.notes.events.note.log)));

    async function load() {
      try {
        const d = await api.events.list(session.activeId, unreadOnly.value);
        rows = d.events ?? []; unread = d.unread ?? 0; draw();
      } catch (e) { toast(e.message, 'bad'); }
    }

    function draw() {
      title.textContent = fill(S.titles.events.title.withUnread, {unread});
      showTable(tableHost, {class: 'table--nowrap table--fixed', minWidth: DimensionLiterals.TABLE.events.minWidth, rows, empty: S.empty.events.empty.none, columns: [
        {label: S.titles.events.col.started, width: DimensionLiterals.TABLE.events.started, render: r => fmtDateTime(r.started_at)},
        {label: S.titles.events.col.opportunity, align: 'left', render: r => h('span', {}, Badge(typeText(r.type)), ' ', polish(r.label))},
        {label: S.titles.events.col.netStart, width: DimensionLiterals.TABLE.events.netStart, render: r => fmt(r.net_bps_start, 2), cellClass: () => 'pos'},
        {label: S.titles.events.col.netMax, width: DimensionLiterals.TABLE.events.netMax, render: r => fmt(r.net_bps_max, 2), cellClass: () => 'pos'},
        {label: S.titles.events.col.size, width: DimensionLiterals.TABLE.events.size, render: r => r.size == null ? S.labels.core.format.none : fill(S.labels.common.unit.amount, {value: fmt(r.size, 4), asset: r.size_asset ?? ''})},
        {label: S.titles.events.col.status, width: DimensionLiterals.TABLE.events.status, render: r => r.ended_at == null ? Badge(S.badges.events.status.active) : S.badges.events.status.ended},
        {label: S.titles.events.col.seen, width: DimensionLiterals.TABLE.events.seen, render: r => r.seen ? S.badges.events.status.seen : h('span', {class: 'mut', text: S.badges.events.status.unread})},
      ]});
    }

    async function markSeen() {
      try { await api.events.seen(session.activeId); await load(); toast(S.messages.events.msg.seen); }
      catch (e) { toast(e.message, 'bad'); }
    }

    this.el = el;
    this.onShow = () => {
      load();
      if (session.activeId != null) life.live(VocabularyLiterals.TOPICS.dashboard, {user_id: session.activeId}, () => load());   // the push after every collector cycle
      life.changed([VocabularyLiterals.CHANGED.events], () => load());
    };
  }
}
