import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Badge, Chips } from '../../../components/badge.js';
import { Button, CloseButton, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm } from '../../../components/dialog.js';
import { CheckboxField, NumberField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form, FormRow } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { session } from '../../../core/session.js';
import { h, render } from '../../../core/dom.js';
import { View } from '../../../core/view.js';

const TYPES = ['spot', 'perp', 'dex'].map(t => ({value: t, label: t}));
const tokenLabel = t => `${t.symbol} (${t.address.slice(0, 4)}…${t.address.slice(-4)})`;

const adminOnly = el => { el.classList.add('admin-only'); return el; };                       // hidden for normal users (the server refuses these writes anyway)
const locked = field => { if (!session.isAdmin) field.input.disabled = true; return field; };

/** What names a market: a CEX/perp market has a venue symbol, a DEX market its two tokens (those added on Admin > Tokens, on the chain of the chosen exchange).
 *  Shared by the add-pair rows and the markets card: `.els` go into the form, `.complete()` / `.body()` read it, `.sync()` re-reads exchanges and tokens. */
function identity(exchange, type, {exchanges, tokens}) {
  const symbol = new TextField({label: S.pairs.label.symbol, width: 'sym'});
  const baseTok = new SelectField({label: S.pairs.label.baseToken, placeholder: S.common.choose}), quoteTok = new SelectField({label: S.pairs.label.quoteToken, placeholder: S.common.choose});
  const isDex = () => type.value === 'dex';
  function sync() {
    const chain = exchanges().find(e => e.id === exchange.number)?.chain ?? null;
    const opts = tokens().filter(t => t.enabled && t.chain === chain).map(t => ({value: t.id, label: tokenLabel(t)}));
    symbol.el.hidden = isDex(); baseTok.el.hidden = quoteTok.el.hidden = !isDex();
    baseTok.setOptions(opts); quoteTok.setOptions(opts);
  }
  exchange.onChange(sync); type.onChange(sync); sync();
  return {els: [symbol.el, baseTok.el, quoteTok.el], sync, clear: () => symbol.clear(),
    complete: () => exchange.value !== '' && (isDex() ? baseTok.value !== '' && quoteTok.value !== '' : symbol.text !== ''),
    body: () => isDex() ? {base_token_id: baseTok.number, quote_token_id: quoteTok.number} : {market_symbol: symbol.text}};
}

/** One repeatable line of the "add pair" form: exchange, market type, symbol or tokens, remove. */
function marketRow(exchangeOptions, data, onRemove) {
  const exchange = new SelectField({label: S.common.label.exchange, options: exchangeOptions, placeholder: S.common.choose});
  const type = new SelectField({label: S.pairs.label.type, options: TYPES});
  const id = identity(exchange, type, data);
  const row = FormRow(exchange.el, type.el, ...id.els, CloseButton(() => { row.remove(); onRemove(row); }));
  return {el: row, isComplete: id.complete, toBody: () => ({exchange_id: exchange.number, market_type: type.value, ...id.body()})};
}

/** Pairs and the markets (exchange + symbol) they trade on. */
export class PairsView extends View {
  constructor(ctx) {
    super({id: 'pairs', label: S.nav.tabs.arbitrage.pairs});
  let pairs = [], exchanges = [], tokens = [], detailId = null, rows = [];
  const data = {exchanges: () => exchanges, tokens: () => tokens};
  const exchangeOptions = () => exchanges.map(e => ({value: e.id, label: e.name}));
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;

  // ---- add pair form
  const base = new TextField({label: S.pairs.label.base, placeholder: 'BTC'}), quote = new TextField({label: S.pairs.label.quote, placeholder: 'USDC', value: 'USDC'});
  const marketsHost = h('div'), addBtn = Button({label: S.pairs.btn.addPair, submit: true});
  const addForm = Form({onSubmit: addPair, layout: 'column'},
    h('div', {class: 'row'}, base.el, quote.el), marketsHost,
    h('div', {class: 'row'}, Button({label: S.pairs.btn.addRow, variant: 'secondary', onClick: addRow}), addBtn));
  const pairsHost = h('div'), detail = Card({hidden: true});
  const el = h('section', {}, h('h1', {text: S.nav.tabs.arbitrage.pairs}),
    Card({title: S.pairs.title.addPair, class: 'admin-only'}, addForm, Note(S.pairs.note.addPair)),
    Card({title: S.common.label.pairs}, pairsHost), detail);

  function addRow() { const r = marketRow(exchangeOptions(), data, gone => { rows = rows.filter(x => x.el !== gone); }); rows.push(r); marketsHost.append(r.el); }

  async function addPair() {
    if (rows.some(r => !r.isComplete())) { toast(S.pairs.msg.rowIncomplete, 'bad'); return; }
    const r = await whileBusy(addBtn, () => act(() => api.pairs.add({base: base.value, quote: quote.value, markets: rows.map(x => x.toBody())}), S.pairs.msg.pairAdded));
    if (r) { base.clear(); rows = []; render(marketsHost); detailId = r.id; load(); }
  }

  const life = this.life;
  async function load() {
    [pairs, exchanges, tokens] = await Promise.all([api.pairs.list(), api.exchanges.list(), api.tokens.list()]);
    drawPairs(); drawDetail();
  }

  function drawPairs() {
    showTable(pairsHost, {rows: pairs, empty: S.pairs.empty.pairs, columns: [
      {label: S.pairs.col.id, key: 'id'}, {label: S.common.label.pair, key: 'name', align: 'left'},
      {label: S.common.label.exchanges, align: 'left', render: p => p.supported_exchanges.length ? Chips(p.supported_exchanges.map(i => Badge(exName(i)))) : '–'},
      {label: S.common.label.markets, render: p => p.markets.length}, {label: S.pairs.col.watchers, key: 'watchers'},
      actionsColumn(p => [
        Button({label: S.common.label.markets, variant: 'secondary', size: 'sm', onClick: () => { detailId = p.id; drawDetail(); detail.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }}),
        adminOnly(Button({label: S.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => removePair(p)})),
      ]),
    ]});

  }

  async function removePair(p) {
    if (!await askConfirm(fill(S.pairs.confirm.deletePair, {name: p.name, markets: p.markets.length, watchers: p.watchers}), S.pairs.confirm.deletePairTitle)) return;
    if (await act(() => api.pairs.remove(p.id), fill(S.pairs.msg.pairDeleted, {name: p.name}))) { if (detailId === p.id) detailId = null; load(); }
  }

  // ---- markets of the selected pair
  // The card is built ONCE per selected pair and then only updated: a push (changed pairs / markets / exchanges / tokens) must not replace the scrolling table wrapper
  // nor throw away what the user is typing into the add-market form.
  let built = null;
  function drawDetail() {
    const p = pairs.find(x => x.id === detailId);
    detail.hidden = !p; if (!p) { built = null; render(detail); return; }
    if (!built || built.id !== p.id) built = buildDetail(p);
    built.update(p);
  }

  function buildDetail(first) {
    let cur = first;
    const saveMarket = async (m, body, okMsg) => { await act(() => api.markets.patch(m.id, body), okMsg); load(); };
    const exchange = new SelectField({label: S.common.label.exchange, options: exchangeOptions(), placeholder: S.common.choose});
    const type = new SelectField({label: S.pairs.label.type, options: TYPES});
    const id = identity(exchange, type, data);
    const fee = new NumberField({label: S.pairs.label.fee, min: 0, step: 0.5});
    const addMarket = async () => {
      if (!id.complete()) { toast(S.pairs.msg.chooseMarket, 'bad'); return; }
      const r = await act(() => api.pairs.addMarket(cur.id, {exchange_id: exchange.number, market_type: type.value, ...id.body(), fee_taker_bps: fee.number}), S.pairs.msg.marketAdded);
      if (r) load();
    };
    const title = h('h2'), tableHost = h('div');
    render(detail, title, tableHost, h('div', {class: 'form-row form-row--spaced admin-only'}, exchange.el, type.el, ...id.els, fee.el, Button({label: S.pairs.btn.addMarket, onClick: addMarket})));
    return {id: first.id, update(p) {
      cur = p; title.textContent = fill(S.pairs.title.marketsOf, {name: p.name});
      exchange.setOptions(exchangeOptions()); id.sync();
      showTable(tableHost, {rows: p.markets, empty: S.pairs.empty.markets, columns: [
        {label: S.pairs.col.id, key: 'id'}, {label: S.common.label.exchange, key: 'exchange', align: 'left'}, {label: S.pairs.label.type, key: 'market_type'},
        {label: S.common.label.symbol, align: 'left', render: m => h('code', {text: m.symbol_label})},
        {label: S.pairs.col.takerFee, render: m => locked(new NumberField({min: 0, step: 0.5, value: m.fee_taker_bps}).onChange(e => saveMarket(m, {fee_taker_bps: +e.target.value}, S.pairs.msg.feeSaved))).el},
        {label: S.common.label.enabled, render: m => locked(new CheckboxField({checked: m.enabled}).onChange(e => saveMarket(m, {enabled: e.target.checked}, e.target.checked ? S.pairs.msg.marketEnabled : S.pairs.msg.marketPaused))).el},
        actionsColumn(m => [
          Button({label: S.pairs.btn.viewLive, variant: 'secondary', size: 'sm', onClick: () => ctx.openLive({pair: cur.id, market: m.id})}),
          adminOnly(Button({label: S.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => removeMarket(m)})),
        ]),
      ]});
    }};
  }

  async function removeMarket(m) {
    if (!await askConfirm(S.pairs.confirm.removeMarket, S.pairs.confirm.removeMarketTitle)) return;
    if (await act(() => api.markets.remove(m.id), S.pairs.msg.marketRemoved)) load();
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed(['pairs', 'markets', 'exchanges', 'tokens'], () => load().catch(() => {}));
    };
  }
}
