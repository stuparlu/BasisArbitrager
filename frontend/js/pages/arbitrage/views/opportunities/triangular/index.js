import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { Button } from '../../../../../components/primitives/button.js';
import { Card, Note } from '../../../../../components/primitives/card.js';
import { askConfirm } from '../../../../../components/feedback/dialog.js';
import { showTable, actionsColumn } from '../../../../../components/display/data-table.js';
import { CheckboxField, NumberField, SelectField } from '../../../../../components/inputs/fields/index.js';
import { Form } from '../../../../../components/inputs/form.js';
import { act, toast } from '../../../../../components/feedback/toast.js';
import { h } from '../../../../../core/dom/build.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import { TriangularOpportunityCard } from './card.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import {IconLiterals} from '../../../../../common/literals/icons/IconLiterals.js';
import {VocabularyLiterals} from '../../../../../common/literals/vocabulary/VocabularyLiterals.js';
import {TimeLiterals} from '../../../../../common/literals/time/TimeLiterals.js';
import { title, route } from '../../../../../common/format/index.js';

const label = w => [title(w.exchange), route(w.markets)].filter(Boolean).join(IconLiterals.SEPARATOR);

/** The Triangular subtab of Opportunities: three markets of ONE exchange, picked by the user (any market type). The collector and
 *  history serve those markets like every other market; one compact card per opportunity shows what the tracker found now.
 *  The watches table and add form stay at the top; history is the Triangular subtab of the History page. */
export class TriangularView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.arbitrage.triangular, label: S.titles.nav.tabs.arbitrage.triangular});
    const life = this.life;
  let watches = [], exchanges = [], pairs = [], pushed = null, pushedAt = 0;
  const cards = new Map();                           // opportunity id -> TriangularOpportunityCard

  const cardsHost = h('div', {class: 'opp-grid'}), watchHost = h('div');
  const emptyCard = Card({class: 'mut'}, S.empty.triangular.empty.watches);

  const exch = new SelectField({label: S.labels.common.label.exchange, placeholder: S.placeholders.common.choose}).onChange(() => syncLegs());
  const leg1 = new SelectField({label: S.labels.triangular.label.leg1, placeholder: S.placeholders.common.choose});
  const leg2 = new SelectField({label: S.labels.triangular.label.leg2, placeholder: S.placeholders.common.choose});
  const leg3 = new SelectField({label: S.labels.triangular.label.leg3, placeholder: S.placeholders.common.choose});
  const gap = new NumberField({label: S.labels.triangular.label.foundAtNet, step: 0.5, placeholder: '0'});
  const form = Form({onSubmit: add}, exch.el, leg1.el, leg2.el, leg3.el, gap.el, Button({label: S.buttons.triangular.btn.add, submit: true}));

  const el = h('section', {},
    Card({title: S.titles.triangular.title.watches}, watchHost, Note(S.notes.triangular.note.watches)),
    Card({title: S.titles.triangular.title.addWatch}, form),
    cardsHost, Note(S.notes.triangular.note.foundNow));

  function drawWatches() {
    showTable(watchHost, {rows: watches, empty: S.empty.triangular.empty.watches, columns: [
      {label: S.labels.common.label.exchange, align: 'left', render: w => title(w.exchange)}, {label: S.titles.triangular.col.route, align: 'left', render: w => route(w.markets) || S.labels.core.format.none},
      {label: S.titles.triangular.col.foundAtNetBps, render: w => new NumberField({step: 0.5, value: w.min_net_bps}).onChange(e => patch(w, {min_net_bps: +e.target.value || 0})).el},
      {label: S.labels.common.label.watching, render: w => new CheckboxField({checked: w.enabled}).onChange(e => patch(w, {enabled: e.target.checked})).el},
      actionsColumn(w => [Button({label: S.buttons.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => remove(w)})]),
    ]});
  }

  /** The pushed part (the `triangles` key of the dashboard message): one card per triangular opportunity. */
  function renderCards(rows, now) {
    const want = rows.map(w => {
      let c = cards.get(w.id); if (!c) cards.set(w.id, c = new TriangularOpportunityCard(w.id));
      c.update(w, {now}); return c.el;
    });
    for (const id of [...cards.keys()]) if (!rows.some(w => w.id === id)) cards.delete(id);
    if (!want.length) want.push(emptyCard);
    want.forEach((node, i) => { if (cardsHost.children[i] !== node) cardsHost.insertBefore(node, cardsHost.children[i] ?? null); });
    while (cardsHost.children.length > want.length) cardsHost.lastElementChild.remove();
  }

  function onPush(d) {
    pushed = d; pushedAt = Date.now(); const t = d.triangles; if (!t) return;
    renderCards(t.watches ?? [], d.now);
  }

  /** Once a second the modal's Age column counts on from the last push. */
  function tickCards() {
    if (!pushed) return;
    const now = pushed.now + (Date.now() - pushedAt);
    for (const card of cards.values()) card.tick(now);
  }

  function syncLegs() {
    const ms = pairs.flatMap(p => p.markets).filter(m => m.exchange_id === exch.number && m.enabled);   // any market type: spot, perp or dex
    const opts = ms.map(m => ({value: m.id, label: m.symbol_label || m.market_symbol}));
    for (const f of [leg1, leg2, leg3]) f.setOptions(opts);
  }

  async function load() {
    [watches, exchanges, pairs] = await Promise.all([api.triangular.list(session.activeId), api.triangular.exchanges(), api.pairs.list()]);
    drawWatches();
    exch.setOptions(exchanges.map(e => ({value: e.id, label: e.name})));
    syncLegs();
    if (pushed) onPush(pushed);
  }

  async function patch(w, body) { if (await act(() => api.triangular.patch(w.id, body), S.messages.common.msg.saved)) load(); }
  async function remove(w) {
    if (!await askConfirm(fill(S.messages.triangular.confirm.stop, {name: label(w)}), S.buttons.common.btn.remove)) return;
    if (await act(() => api.triangular.remove(w.id), S.messages.common.msg.removed)) load();
  }
  async function add() {
    if (exch.number == null) { toast(S.messages.triangular.msg.chooseExchange, 'bad'); return; }
    const ids = [leg1.number, leg2.number, leg3.number];
    if (ids.some(x => x == null) || new Set(ids).size < 3) { toast(S.messages.triangular.msg.chooseMarkets, 'bad'); return; }
    const body = {user_id: session.activeId, exchange_id: exch.number, market_ids: ids, min_net_bps: gap.number ?? 0};
    if (await act(() => api.triangular.add(body), S.messages.triangular.msg.watchAdded)) load();
  }

    this.el = el;
    this.onShow = () => {
      pushed = null; cards.clear(); cardsHost.replaceChildren();
      load().catch(e => toast(e.message, 'bad'));
      if (session.activeId != null) life.live(VocabularyLiterals.TOPICS.dashboard, {user_id: session.activeId}, onPush);
      else renderCards([]);
      life.every(TimeLiterals.AGE_TICK_MS, tickCards);
      life.changed([VocabularyLiterals.CHANGED.triangular, VocabularyLiterals.CHANGED.exchanges, VocabularyLiterals.CHANGED.watchlist, VocabularyLiterals.CHANGED.pairs, VocabularyLiterals.CHANGED.markets], () => load().catch(() => {}));
    };
  }
}
