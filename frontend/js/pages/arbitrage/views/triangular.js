import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { askConfirm } from '../../../components/dialog.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { CheckboxField, NumberField, SelectField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { session } from '../../../core/session.js';
import { TriangularOpportunityCard } from '../cards/triangular.js';

const label = w => `${w.exchange}${w.start_asset ? ' · ' + w.start_asset : ''}`;

/** The Triangular subtab of Opportunities: three markets of ONE exchange, picked by the user (any market type). The collector and
 *  history serve those markets like every other market; one compact card per opportunity shows what the tracker found now.
 *  The watches table and add form stay at the top; history is the Triangular subtab of the History page. */
export class TriangularView extends View {
  constructor() {
    super({id: 'triangular', label: S.nav.tabs.arbitrage.triangular});
    const life = this.life;
  let watches = [], exchanges = [], pairs = [], pushed = null;
  const cards = new Map();                           // opportunity id -> TriangularOpportunityCard

  const cardsHost = h('div', {class: 'opp-grid'}), watchHost = h('div');
  const emptyCard = Card({class: 'mut'}, S.triangular.empty.watches);

  const exch = new SelectField({label: S.common.label.exchange, placeholder: S.common.choose}).onChange(() => syncLegs());
  const leg1 = new SelectField({label: S.triangular.label.leg1, placeholder: S.common.choose});
  const leg2 = new SelectField({label: S.triangular.label.leg2, placeholder: S.common.choose});
  const leg3 = new SelectField({label: S.triangular.label.leg3, placeholder: S.common.choose});
  const gap = new NumberField({label: S.triangular.label.foundAtNet, step: 0.5, placeholder: '0'});
  const form = Form({onSubmit: add}, exch.el, leg1.el, leg2.el, leg3.el, gap.el, Button({label: S.triangular.btn.add, submit: true}));

  const el = h('section', {},
    Card({title: S.triangular.title.watches}, watchHost, Note(S.triangular.note.watches)),
    Card({title: S.triangular.title.addWatch}, form),
    cardsHost, Note(S.triangular.note.foundNow));

  function drawWatches() {
    showTable(watchHost, {rows: watches, empty: S.triangular.empty.watches, columns: [
      {label: S.common.label.exchange, key: 'exchange', align: 'left'}, {label: S.triangular.col.startAsset, align: 'left', render: w => w.start_asset ?? S.triangular.msg.anyAsset},
      {label: S.triangular.col.foundAtNetBps, render: w => new NumberField({step: 0.5, value: w.min_net_bps}).onChange(e => patch(w, {min_net_bps: +e.target.value || 0})).el},
      {label: S.common.label.watching, render: w => new CheckboxField({checked: w.enabled}).onChange(e => patch(w, {enabled: e.target.checked})).el},
      actionsColumn(w => [Button({label: S.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => remove(w)})]),
    ]});
  }

  /** The pushed part (the `triangles` key of the dashboard message): one card per triangular opportunity. */
  function renderCards(rows) {
    const want = rows.map(w => {
      let c = cards.get(w.id); if (!c) cards.set(w.id, c = new TriangularOpportunityCard(w.id));
      c.update(w); return c.el;
    });
    for (const id of [...cards.keys()]) if (!rows.some(w => w.id === id)) cards.delete(id);
    if (!want.length) want.push(emptyCard);
    want.forEach((node, i) => { if (cardsHost.children[i] !== node) cardsHost.insertBefore(node, cardsHost.children[i] ?? null); });
    while (cardsHost.children.length > want.length) cardsHost.lastElementChild.remove();
  }

  function onPush(d) {
    pushed = d; const t = d.triangles; if (!t) return;
    renderCards(t.watches ?? []);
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

  async function patch(w, body) { if (await act(() => api.triangular.patch(w.id, body), S.common.msg.saved)) load(); }
  async function remove(w) {
    if (!await askConfirm(fill(S.triangular.confirm.stop, {name: label(w)}), S.common.btn.remove)) return;
    if (await act(() => api.triangular.remove(w.id), S.common.msg.removed)) load();
  }
  async function add() {
    if (exch.number == null) { toast(S.triangular.msg.chooseExchange, 'bad'); return; }
    const ids = [leg1.number, leg2.number, leg3.number];
    if (ids.some(x => x == null) || new Set(ids).size < 3) { toast(S.triangular.msg.chooseMarkets, 'bad'); return; }
    const body = {user_id: session.activeId, exchange_id: exch.number, market_ids: ids, min_net_bps: gap.number ?? 0};
    if (await act(() => api.triangular.add(body), S.triangular.msg.watchAdded)) load();
  }

    this.el = el;
    this.onShow = () => {
      pushed = null; cards.clear(); cardsHost.replaceChildren();
      load().catch(e => toast(e.message, 'bad'));
      if (session.activeId != null) life.live('dashboard', {user_id: session.activeId}, onPush);
      else renderCards([]);
      life.changed(['triangular', 'exchanges', 'watchlist', 'pairs', 'markets'], () => load().catch(() => {}));
    };
  }
}
