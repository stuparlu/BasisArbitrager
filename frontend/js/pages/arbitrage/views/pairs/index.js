import { api } from '../../../../api/index.js';
import { S, fill } from '../../../../common/literals/index.js';
import { Badge, Chips } from '../../../../components/primitives/badge.js';
import { Button, CloseButton, whileBusy } from '../../../../components/primitives/button.js';
import { Card, Note } from '../../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../../components/display/data-table.js';
import { askConfirm } from '../../../../components/feedback/dialog.js';
import { CheckboxField, NumberField, SelectField, TextField } from '../../../../components/inputs/fields/index.js';
import { Form, FormRow } from '../../../../components/inputs/form.js';
import { act, toast } from '../../../../components/feedback/toast.js';
import { session } from '../../../../core/state/session.js';
import { h, render } from '../../../../core/dom/build.js';
import { View } from '../../../../core/view/view.js';
import {RouteLiterals} from '../../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title as titleCase, marketType } from '../../../../common/format/index.js';

const TYPES = ['spot', 'perp', 'dex'].map(t => ({value: t, label: marketType(t)}));
const tokenLabel = t => `${t.symbol} (${t.address.slice(0, 4)}…${t.address.slice(-4)})`;

const adminOnly = el => { el.classList.add('admin-only'); return el; };                       // hidden for normal users (the server refuses these writes anyway)
const locked = field => { if (!session.isAdmin) field.input.disabled = true; return field; };

/** What names a market: a CEX/perp market has a venue symbol, a DEX market its two tokens (those added on Admin > Tokens, on the chain of the chosen exchange).
 *  Shared by the add-pair rows and the markets card: `.els` go into the form, `.complete()` / `.body()` read it, `.sync()` re-reads exchanges and tokens. */
function identity(exchange, type, {exchanges, tokens}) {
  const symbol = new TextField({label: S.labels.pairs.label.symbol, width: 'sym'});
  const baseTok = new SelectField({label: S.labels.pairs.label.baseToken, placeholder: S.placeholders.common.choose}), quoteTok = new SelectField({label: S.labels.pairs.label.quoteToken, placeholder: S.placeholders.common.choose});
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
  const exchange = new SelectField({label: S.labels.common.label.exchange, options: exchangeOptions, placeholder: S.placeholders.common.choose});
  const type = new SelectField({label: S.labels.pairs.label.type, options: TYPES});
  const id = identity(exchange, type, data);
  const row = FormRow(exchange.el, type.el, ...id.els, CloseButton(() => { row.remove(); onRemove(row); }));
  return {el: row, isComplete: id.complete, toBody: () => ({exchange_id: exchange.number, market_type: type.value, ...id.body()})};
}

/** Pairs and the markets (exchange + symbol) they trade on. */
export class PairsView extends View {
  constructor(ctx) {
    super({id: RouteLiterals.VIEWS.arbitrage.pairs, label: S.titles.nav.tabs.arbitrage.pairs});
  let pairs = [], exchanges = [], tokens = [], detailId = null, rows = [];
  const data = {exchanges: () => exchanges, tokens: () => tokens};
  const exchangeOptions = () => exchanges.map(e => ({value: e.id, label: titleCase(e.name)}));
  const exName = id => titleCase(exchanges.find(e => e.id === id)?.name) ?? `#${id}`;

  // ---- add pair form
  const base = new TextField({label: S.labels.pairs.label.base, placeholder: 'BTC'}), quote = new TextField({label: S.labels.pairs.label.quote, placeholder: 'USDC', value: 'USDC'});
  const marketsHost = h('div'), addBtn = Button({label: S.buttons.pairs.btn.addPair, submit: true});
  const addForm = Form({onSubmit: addPair, layout: 'column'},
    h('div', {class: 'row'}, base.el, quote.el), marketsHost,
    h('div', {class: 'row'}, Button({label: S.buttons.pairs.btn.addRow, variant: 'secondary', onClick: addRow}), addBtn));
  const pairsHost = h('div'), detail = Card({hidden: true});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.arbitrage.pairs}),
    Card({title: S.titles.pairs.title.addPair, class: 'admin-only'}, addForm, Note(S.notes.pairs.note.addPair)),
    Card({title: S.labels.common.label.pairs}, pairsHost), detail);

  function addRow() { const r = marketRow(exchangeOptions(), data, gone => { rows = rows.filter(x => x.el !== gone); }); rows.push(r); marketsHost.append(r.el); }

  async function addPair() {
    if (rows.some(r => !r.isComplete())) { toast(S.messages.pairs.msg.rowIncomplete, 'bad'); return; }
    const r = await whileBusy(addBtn, () => act(() => api.pairs.add({base: base.value, quote: quote.value, markets: rows.map(x => x.toBody())}), S.messages.pairs.msg.pairAdded));
    if (r) { base.clear(); rows = []; render(marketsHost); detailId = r.id; load(); }
  }

  const life = this.life;
  async function load() {
    [pairs, exchanges, tokens] = await Promise.all([api.pairs.list(), api.exchanges.list(), api.tokens.list()]);
    drawPairs(); drawDetail();
  }

  function drawPairs() {
    showTable(pairsHost, {rows: pairs, empty: S.empty.pairs.empty.pairs, columns: [
      {label: S.titles.pairs.col.id, key: 'id'}, {label: S.labels.common.label.pair, key: 'name', align: 'left'},
      {label: S.labels.common.label.exchanges, align: 'left', render: p => p.supported_exchanges.length ? Chips(p.supported_exchanges.map(i => Badge(exName(i)))) : S.labels.core.format.none},
      {label: S.labels.common.label.markets, render: p => p.markets.length}, {label: S.titles.pairs.col.watchers, key: 'watchers'},
      actionsColumn(p => [
        Button({label: S.labels.common.label.markets, variant: 'secondary', size: 'sm', onClick: () => { detailId = p.id; drawDetail(); detail.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }}),
        adminOnly(Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => removePair(p)})),
      ]),
    ]});

  }

  async function removePair(p) {
    if (!await askConfirm(fill(S.messages.pairs.confirm.deletePair, {name: p.name, markets: p.markets.length, watchers: p.watchers}), S.messages.pairs.confirm.deletePairTitle)) return;
    if (await act(() => api.pairs.remove(p.id), fill(S.messages.pairs.msg.pairDeleted, {name: p.name}))) { if (detailId === p.id) detailId = null; load(); }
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
    const exchange = new SelectField({label: S.labels.common.label.exchange, options: exchangeOptions(), placeholder: S.placeholders.common.choose});
    const type = new SelectField({label: S.labels.pairs.label.type, options: TYPES});
    const id = identity(exchange, type, data);
    const fee = new NumberField({label: S.labels.pairs.label.fee, min: 0, step: 0.5});
    const addMarket = async () => {
      if (!id.complete()) { toast(S.messages.pairs.msg.chooseMarket, 'bad'); return; }
      const r = await act(() => api.pairs.addMarket(cur.id, {exchange_id: exchange.number, market_type: type.value, ...id.body(), fee_taker_bps: fee.number}), S.messages.pairs.msg.marketAdded);
      if (r) load();
    };
    const title = h('h2'), tableHost = h('div');
    render(detail, title, tableHost, h('div', {class: 'form-row form-row--spaced admin-only'}, exchange.el, type.el, ...id.els, fee.el, Button({label: S.buttons.pairs.btn.addMarket, onClick: addMarket})));
    return {id: first.id, update(p) {
      cur = p; title.textContent = fill(S.titles.pairs.title.marketsOf, {name: p.name});
      exchange.setOptions(exchangeOptions()); id.sync();
      showTable(tableHost, {rows: p.markets, empty: S.empty.pairs.empty.markets, columns: [
        {label: S.titles.pairs.col.id, key: 'id'}, {label: S.labels.common.label.exchange, align: 'left', render: m => titleCase(m.exchange)}, {label: S.labels.pairs.label.type, render: m => marketType(m.market_type)},
        {label: S.labels.common.label.symbol, align: 'left', render: m => h('code', {text: m.symbol_label})},
        {label: S.titles.pairs.col.takerFee, render: m => locked(new NumberField({min: 0, step: 0.5, value: m.fee_taker_bps}).onChange(e => saveMarket(m, {fee_taker_bps: +e.target.value}, S.messages.pairs.msg.feeSaved))).el},
        {label: S.labels.common.label.enabled, render: m => locked(new CheckboxField({checked: m.enabled}).onChange(e => saveMarket(m, {enabled: e.target.checked}, e.target.checked ? S.messages.pairs.msg.marketEnabled : S.messages.pairs.msg.marketPaused))).el},
        actionsColumn(m => [
          Button({label: S.buttons.pairs.btn.viewLive, variant: 'secondary', size: 'sm', onClick: () => ctx.openLive({pair: cur.id, market: m.id})}),
          adminOnly(Button({label: S.buttons.common.btn.remove, variant: 'danger', size: 'sm', onClick: () => removeMarket(m)})),
        ]),
      ]});
    }};
  }

  async function removeMarket(m) {
    if (!await askConfirm(S.messages.pairs.confirm.removeMarket, S.messages.pairs.confirm.removeMarketTitle)) return;
    if (await act(() => api.markets.remove(m.id), S.messages.pairs.msg.marketRemoved)) load();
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.pairs, VocabularyLiterals.CHANGED.markets, VocabularyLiterals.CHANGED.exchanges, VocabularyLiterals.CHANGED.tokens], () => load().catch(() => {}));
    };
  }
}
