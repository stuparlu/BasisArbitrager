import { api } from '../../../../../api/index.js';
import { S, fill } from '../../../../../common/literals/index.js';
import { Badge, Chips } from '../../../../../components/primitives/badge.js';
import { Button } from '../../../../../components/primitives/button.js';
import { Card, Note } from '../../../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../../../components/display/data-table.js';
import { CheckGroup, CheckboxField, NumberField, SelectField } from '../../../../../components/inputs/fields/index.js';
import { Form } from '../../../../../components/inputs/form.js';
import { askConfirm } from '../../../../../components/feedback/dialog.js';
import { act, toast } from '../../../../../components/feedback/toast.js';
import { h } from '../../../../../core/dom/build.js';
import { View } from '../../../../../core/view/view.js';
import { session } from '../../../../../core/state/session.js';
import { CrossExchangeOpportunityCard } from './card.js';
import {RouteLiterals} from '../../../../../common/literals/routes/RouteLiterals.js';
import {TimeLiterals} from '../../../../../common/literals/time/TimeLiterals.js';
import {VocabularyLiterals} from '../../../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title } from '../../../../../common/format/index.js';

/** The Cross-Exchange subtab of Opportunities: one watched pair on several exchanges, a compact card per opportunity (updated in
 *  place from the dashboard push) plus the add / pause / edit-exchanges / remove rows. */
export class CrossExchangeView extends View {
  constructor() {
    super({id: RouteLiterals.SUBTABS.crossExchange, label: S.titles.opportunities.subtab.crossExchange});
    const life = this.life;
    let watches = [], pairs = [], exchanges = [];
    const editing = new Map();                         // watch id -> CheckGroup while its exchanges are being edited
    const exName = id => title(exchanges.find(e => e.id === id)?.name) ?? `#${id}`;
    const exOptions = pair => (pair?.supported_exchanges || []).map(i => ({value: i, label: exName(i)}));

    const tableHost = h('div'), cardsHost = h('div', {class: 'opp-grid'});
    const cards = new Map();                           // opportunity id -> CrossExchangeOpportunityCard (persistent, updated in place)
    const emptyCard = Card({class: 'mut'}, S.empty.opportunities.empty.cards);
    let pushed = null, pushedAt = 0;                   // last dashboard push and when it arrived (local clock, for the Age column)
    const pair = new SelectField({label: S.labels.common.label.pair, options: []}).onChange(() => syncExchanges());
    const exch = new CheckGroup({empty: S.empty.opportunities.empty.pairNoMarkets});
    const gap = new NumberField({label: S.labels.opportunities.label.minGapBps, min: 0, step: 0.5, value: 0});
    const form = Form({onSubmit: add}, pair.el, h('div', {class: 'field'}, h('span', {text: S.labels.common.label.exchanges}), exch.el), gap.el, Button({label: S.buttons.opportunities.btn.watch, submit: true}));
    const el = h('div', {}, Card({title: S.titles.opportunities.title.watched}, tableHost, Note(S.notes.opportunities.note.enabledOnly)),
      Card({title: S.titles.opportunities.title.add}, form), cardsHost);

    function syncExchanges() {
      const p = pairs.find(x => x.id === pair.number);
      exch.setOptions(exOptions(p), p ? p.supported_exchanges : []);
    }

    /** Update the cards in place; only nodes that left or entered are inserted/removed, so table scroll survives a push. */
    function renderCards(rows, now) {
      const anyDex = rows.some(w => w.markets.some(m => m.market_type === 'dex'));
      const want = rows.map(w => {
        let c = cards.get(w.id); if (!c) cards.set(w.id, c = new CrossExchangeOpportunityCard(w.id));
        c.update(w, {now, dex: anyDex}); return c.el;
      });
      for (const id of [...cards.keys()]) if (!rows.some(w => w.id === id)) cards.delete(id);
      if (!want.length) want.push(emptyCard);
      // move a node only when it is out of place (moving a node resets the scroll of the tables inside it)
      want.forEach((node, i) => { if (cardsHost.children[i] !== node) cardsHost.insertBefore(node, cardsHost.children[i] ?? null); });
      while (cardsHost.children.length > want.length) cardsHost.lastElementChild.remove();
    }

    function onPush(d) {
      pushed = d; pushedAt = Date.now();
      renderCards(d.watches, d.now);
    }

    /** Once a second the Age column counts on from the last push (a quote that stops being refreshed keeps ageing and turns grey). */
    function tickCards() {
      if (!pushed) return;
      const now = pushed.now + (Date.now() - pushedAt);
      for (const card of cards.values()) card.tick(now);
    }

    async function load() {
      [watches, pairs, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.pairs.list(), api.exchanges.list()]);
      editing.clear(); drawTable();
      const watched = new Set(watches.map(w => w.pair_id)), avail = pairs.filter(p => !watched.has(p.id));
      pair.setOptions(avail.map(p => ({value: p.id, label: p.name})));
      if (!avail.length) pair.dropdown.setOptions([{value: '', label: S.placeholders.opportunities.placeholder.noPairsLeft}]);
      syncExchanges();
    }

    function drawTable() {
      showTable(tableHost, {rows: watches, empty: S.empty.opportunities.empty.nothing, columns: [
        {label: S.titles.opportunities.col.id, key: 'id'}, {label: S.labels.common.label.pair, key: 'pair', align: 'left'},
        {label: S.labels.common.label.exchanges, align: 'left', render: w => editing.has(w.id) ? editing.get(w.id).el : Chips(w.exchange_ids.map(i => Badge(exName(i))))},
        {label: S.titles.opportunities.col.minGapBps, render: w => new NumberField({min: 0, step: 0.5, value: w.min_gap_bps}).onChange(e => patch(w, {min_gap_bps: +e.target.value || 0}, S.messages.common.msg.saved)).el},
        {label: S.labels.common.label.watching, render: w => new CheckboxField({checked: w.enabled}).onChange(e => patch(w, {enabled: e.target.checked}, e.target.checked ? S.labels.common.label.watching : S.messages.opportunities.msg.paused)).el},
        actionsColumn(w => [
          editing.has(w.id)
            ? Button({label: S.buttons.common.btn.save, variant: 'secondary', size: 'sm', onClick: () => saveExchanges(w)})
            : Button({label: S.labels.common.label.exchanges, variant: 'secondary', size: 'sm', onClick: () => { editing.set(w.id, new CheckGroup({options: exOptions(pairs.find(p => p.id === w.pair_id)), selected: w.exchange_ids})); drawTable(); }}),
          Button({label: S.buttons.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => remove(w)}),
        ]),
      ]});
    }

    async function patch(w, body, okMsg) { await act(() => api.watchlist.patch(w.id, body), okMsg); load(); }
    async function saveExchanges(w) { if (await act(() => api.watchlist.patch(w.id, {exchange_ids: editing.get(w.id).value}), S.messages.common.msg.saved)) load(); }
    async function remove(w) {
      if (!await askConfirm(fill(S.messages.opportunities.confirm.stop, {pair: w.pair}), S.messages.opportunities.confirm.stopBtn)) return;
      if (await act(() => api.watchlist.remove(w.id), S.messages.common.msg.removed)) load();
    }
    async function add() {
      if (pair.number == null) { toast(S.messages.opportunities.msg.noPair, 'bad'); return; }
      if (await act(() => api.watchlist.add({user_id: session.activeId, pair_id: pair.number, exchange_ids: exch.value, min_gap_bps: gap.number || 0}), S.messages.opportunities.msg.added)) load();
    }

    this.el = el;
    this.onShow = () => {
      pushed = null; cards.clear(); cardsHost.replaceChildren();
      load().catch(e => toast(e.message, 'bad'));
      if (session.activeId != null) life.live(VocabularyLiterals.TOPICS.dashboard, {user_id: session.activeId}, onPush);
      else renderCards([], Date.now());
      life.changed([VocabularyLiterals.CHANGED.watchlist, VocabularyLiterals.CHANGED.pairs, VocabularyLiterals.CHANGED.markets, VocabularyLiterals.CHANGED.exchanges, VocabularyLiterals.CHANGED.tokens], () => load().catch(() => {}));
      life.every(TimeLiterals.AGE_TICK_MS, tickCards);
    };
  }
}
