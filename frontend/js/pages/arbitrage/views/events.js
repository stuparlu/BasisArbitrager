import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable } from '../../../components/data-table.js';
import { CheckboxField } from '../../../components/fields/index.js';
import { toast } from '../../../components/toast.js';
import { h } from '../../../core/dom.js';
import { fmt, fmtDateTime } from '../../../core/format.js';
import { session } from '../../../core/session.js';
import { View } from '../../../core/view.js';
import { S, fill } from '../../../strings.js';

const typeText = t => t === 'triangular' ? S.events.type.triangular : S.events.type.cross;

/** The event log: one row per rising edge the collector detected, with the unread counter and a mark-all-seen action. */
export class EventsView extends View {
  constructor() {
    super({id: 'events', label: S.nav.tabs.arbitrage.events});
    const life = this.life;
    let rows = [], unread = 0;

    const tableHost = h('div');
    const title = h('span');
    const unreadOnly = new CheckboxField({label: S.events.label.unreadOnly}).onChange(() => load());
    const refresh = Button({label: S.events.btn.refresh, variant: 'secondary', onClick: () => load()});
    const seen = Button({label: S.events.btn.seen, variant: 'secondary', onClick: markSeen});
    const toolbar = h('div', {class: 'row'}, unreadOnly.el, refresh, seen);
    const el = h('section', {}, h('h1', {}, title), Card({title: S.events.title.list}, toolbar, tableHost, Note(S.events.note.log)));

    async function load() {
      try {
        const d = await api.events.list(session.activeId, unreadOnly.value);
        rows = d.events ?? []; unread = d.unread ?? 0; draw();
      } catch (e) { toast(e.message, 'bad'); }
    }

    function draw() {
      title.textContent = fill(S.events.title.withUnread, {unread});
      showTable(tableHost, {class: 'table--nowrap table--fixed', minWidth: '900px', rows, empty: S.events.empty.none, columns: [
        {label: S.events.col.started, width: '170px', render: r => fmtDateTime(r.started_at)},
        {label: S.events.col.opportunity, align: 'left', render: r => h('span', {}, Badge(typeText(r.type)), ' ', r.label)},
        {label: S.events.col.netStart, width: '100px', render: r => fmt(r.net_bps_start, 2), cellClass: () => 'pos'},
        {label: S.events.col.netMax, width: '100px', render: r => fmt(r.net_bps_max, 2), cellClass: () => 'pos'},
        {label: S.events.col.size, width: '150px', render: r => r.size == null ? '–' : fill(S.common.unit.amount, {value: fmt(r.size, 4), asset: r.size_asset ?? ''})},
        {label: S.events.col.status, width: '110px', render: r => r.ended_at == null ? Badge(S.events.status.active) : S.events.status.ended},
        {label: S.events.col.seen, width: '80px', render: r => r.seen ? S.events.status.seen : h('span', {class: 'mut', text: S.events.status.unread})},
      ]});
    }

    async function markSeen() {
      try { await api.events.seen(session.activeId); await load(); toast(S.events.msg.seen); }
      catch (e) { toast(e.message, 'bad'); }
    }

    this.el = el;
    this.onShow = () => {
      load();
      if (session.activeId != null) life.live('dashboard', {user_id: session.activeId}, () => load());   // the push after every collector cycle
      life.changed(['events'], () => load());
    };
  }
}
