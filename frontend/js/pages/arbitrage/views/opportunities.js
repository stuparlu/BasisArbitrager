import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Badge, Chips } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { CheckGroup, CheckboxField, NumberField, SelectField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { askConfirm } from '../../../components/dialog.js';
import { act, toast } from '../../../components/toast.js';
import { h } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { session } from '../../../core/session.js';
import { CrossExchangeOpportunityCard } from '../cards/cross-exchange.js';
import { TriangularView } from './triangular.js';

/** Opportunities of the active user: the cross-exchange cards that used to sit on the Dashboard, plus add / pause / remove rows. */
export class OpportunitiesView extends View {
  constructor() {
    super({id: 'opportunities', label: S.nav.tabs.arbitrage.opportunities});
  let watches = [], pairs = [], exchanges = [];
  const editing = new Map();                         // watch id -> CheckGroup while its exchanges are being edited
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;
  const exOptions = pair => (pair?.supported_exchanges || []).map(i => ({value: i, label: exName(i)}));

  const scope = h('span', {class: 'mut'}), tableHost = h('div'), cardsHost = h('div', {class: 'opp-grid'});
  const cards = new Map();                           // opportunity id -> CrossExchangeOpportunityCard (persistent, updated in place)
  const emptyCard = Card({class: 'mut'}, S.opportunities.empty.cards);
  let pushed = null, pushedAt = 0;                   // last dashboard push and when it arrived (local clock, for the Age column)
  const pair = new SelectField({label: S.common.label.pair, options: []}).onChange(() => syncExchanges());
  const exch = new CheckGroup({empty: S.watchlist.empty.pairNoMarkets});
  const gap = new NumberField({label: S.watchlist.label.minGapBps, min: 0, step: 0.5, value: 0});
  const form = Form({onSubmit: add}, pair.el, h('div', {class: 'field'}, h('span', {text: S.common.label.exchanges}), exch.el), gap.el, Button({label: S.watchlist.btn.watch, submit: true}));
  const tri = new TriangularView();
  const tabCross = h('a', {class: 'tabs__tab is-active', href: '#arbitrage/opportunities', text: S.opportunities.subtab.crossExchange});
  const tabTri = h('a', {class: 'tabs__tab', href: '#arbitrage/opportunities/triangular', text: S.nav.tabs.arbitrage.triangular});
  const crossPanel = h('div', {}, Card({title: S.watchlist.title.watched}, tableHost, Note(S.watchlist.note.enabledOnly)),
    Card({title: S.watchlist.title.add}, form), cardsHost);
  tri.el.hidden = true;
  const el = h('section', {}, h('h1', {}, S.nav.tabs.arbitrage.opportunities + ' ', scope), h('nav', {class: 'tabs'}, tabCross, tabTri), crossPanel, tri.el);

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

  function startCross() {
    pushed = null; cards.clear(); cardsHost.replaceChildren();
    if (session.activeId != null) life.live('dashboard', {user_id: session.activeId}, onPush);
    else renderCards([], Date.now());
    life.changed(['watchlist', 'pairs', 'markets', 'exchanges', 'tokens'], () => load().catch(() => {}));
    life.every(1000, tickCards);
  }

  /** Cross-Exchange and Triangular are subtabs of this page; the URL keeps the choice (#arbitrage/opportunities/triangular). */
  function selectTab(tab) {
    tabCross.classList.toggle('is-active', tab === 'cross');
    tabTri.classList.toggle('is-active', tab === 'tri');
    crossPanel.hidden = tab !== 'cross';
    tri.el.hidden = tab !== 'tri';
    if (tab === 'tri') { life.stop(); tri.show(); }
    else { tri.hide(); startCross(); }
  }

  const life = this.life;
  async function load() {
    [watches, pairs, exchanges] = await Promise.all([api.watchlist.list(session.activeId), api.pairs.list(), api.exchanges.list()]);
    scope.textContent = session.user ? fill(S.watchlist.msg.scope, {user: session.user.username}) : '';
    editing.clear(); drawTable();
    const watched = new Set(watches.map(w => w.pair_id)), avail = pairs.filter(p => !watched.has(p.id));
    pair.setOptions(avail.map(p => ({value: p.id, label: p.name})));
    if (!avail.length) pair.dropdown.setOptions([{value: '', label: S.watchlist.placeholder.noPairsLeft}]);
    syncExchanges();
  }

  function drawTable() {
    showTable(tableHost, {rows: watches, empty: S.watchlist.empty.nothing, columns: [
      {label: S.watchlist.col.id, key: 'id'}, {label: S.common.label.pair, key: 'pair', align: 'left'},
      {label: S.common.label.exchanges, align: 'left', render: w => editing.has(w.id) ? editing.get(w.id).el : Chips(w.exchange_ids.map(i => Badge(exName(i))))},
      {label: S.watchlist.col.minGapBps, render: w => new NumberField({min: 0, step: 0.5, value: w.min_gap_bps}).onChange(e => patch(w, {min_gap_bps: +e.target.value || 0}, S.common.msg.saved)).el},
      {label: S.common.label.watching, render: w => new CheckboxField({checked: w.enabled}).onChange(e => patch(w, {enabled: e.target.checked}, e.target.checked ? S.common.label.watching : S.watchlist.msg.paused)).el},
      actionsColumn(w => [
        editing.has(w.id)
          ? Button({label: S.common.btn.save, variant: 'secondary', size: 'sm', onClick: () => saveExchanges(w)})
          : Button({label: S.common.label.exchanges, variant: 'secondary', size: 'sm', onClick: () => { editing.set(w.id, new CheckGroup({options: exOptions(pairs.find(p => p.id === w.pair_id)), selected: w.exchange_ids})); drawTable(); }}),
        Button({label: S.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => remove(w)}),
      ]),
    ]});

  }

  async function patch(w, body, okMsg) { await act(() => api.watchlist.patch(w.id, body), okMsg); load(); }
  async function saveExchanges(w) { if (await act(() => api.watchlist.patch(w.id, {exchange_ids: editing.get(w.id).value}), S.common.msg.saved)) load(); }
  async function remove(w) {
    if (!await askConfirm(fill(S.watchlist.confirm.stop, {pair: w.pair}), S.watchlist.confirm.stopBtn)) return;
    if (await act(() => api.watchlist.remove(w.id), S.common.msg.removed)) load();
  }
  async function add() {
    if (pair.number == null) { toast(S.watchlist.msg.noPair, 'bad'); return; }
    if (await act(() => api.watchlist.add({user_id: session.activeId, pair_id: pair.number, exchange_ids: exch.value, min_gap_bps: gap.number || 0}), S.watchlist.msg.added)) load();
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      selectTab(location.hash.split('/')[2] === 'triangular' ? 'tri' : 'cross');
    };
    this.onHide = () => tri.hide();
  }
}
