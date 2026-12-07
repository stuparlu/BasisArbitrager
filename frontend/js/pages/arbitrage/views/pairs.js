import { api } from '../../../api/index.js';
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
import { lifecycle } from '../../../core/lifecycle.js';

const TYPES = ['spot', 'perp', 'dex'].map(t => ({value: t, label: t}));
const SYMBOL_LABEL = 'Market symbol';
const tokenLabel = t => `${t.symbol} (${t.address.slice(0, 4)}…${t.address.slice(-4)})`;

const adminOnly = el => { el.classList.add('admin-only'); return el; };                       // hidden for normal users (the server refuses these writes anyway)
const locked = field => { if (!session.isAdmin) field.input.disabled = true; return field; };

/** What names a market: a CEX/perp market has a venue symbol, a DEX market its two tokens (those added on Admin > Tokens, on the chain of the chosen exchange).
 *  Shared by the add-pair rows and the markets card: `.els` go into the form, `.complete()` / `.body()` read it, `.sync()` re-reads exchanges and tokens. */
function identity(exchange, type, {exchanges, tokens}) {
  const symbol = new TextField({label: SYMBOL_LABEL, width: 'sym'});
  const baseTok = new SelectField({label: 'Base token', placeholder: '— choose —'}), quoteTok = new SelectField({label: 'Quote token', placeholder: '— choose —'});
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
  const exchange = new SelectField({label: 'Exchange', options: exchangeOptions, placeholder: '— choose —'});
  const type = new SelectField({label: 'Type', options: TYPES});
  const id = identity(exchange, type, data);
  const row = FormRow(exchange.el, type.el, ...id.els, CloseButton(() => { row.remove(); onRemove(row); }));
  return {el: row, isComplete: id.complete, toBody: () => ({exchange_id: exchange.number, market_type: type.value, ...id.body()})};
}

/** Pairs and the markets (exchange + symbol) they trade on. */
export function createPairs(ctx) {
  let pairs = [], exchanges = [], tokens = [], detailId = null, rows = [];
  const data = {exchanges: () => exchanges, tokens: () => tokens};
  const exchangeOptions = () => exchanges.map(e => ({value: e.id, label: e.name}));
  const exName = id => exchanges.find(e => e.id === id)?.name ?? `#${id}`;

  // ---- add pair form
  const base = new TextField({label: 'Base', placeholder: 'BTC'}), quote = new TextField({label: 'Quote', placeholder: 'USDC', value: 'USDC'});
  const marketsHost = h('div'), addBtn = Button({label: 'Add pair', submit: true});
  const addForm = Form({onSubmit: addPair, layout: 'column'},
    h('div', {class: 'row'}, base.el, quote.el), marketsHost,
    h('div', {class: 'row'}, Button({label: '+ market', variant: 'secondary', onClick: addRow}), addBtn));
  const pairsHost = h('div'), detail = Card({hidden: true});
  const el = h('section', {}, h('h1', {text: 'Pairs & markets'}),
    Card({title: 'Add pair', class: 'admin-only'}, addForm, Note('No markets are added by default: click "+ market" for each one. Each market is checked against its exchange before saving (Jupiter: swap route between the two tokens; Bybit: symbol exists). A DEX market names its base and quote token: add the tokens first on Admin > Tokens.')),
    Card({title: 'Pairs'}, pairsHost), detail);

  function addRow() { const r = marketRow(exchangeOptions(), data, gone => { rows = rows.filter(x => x.el !== gone); }); rows.push(r); marketsHost.append(r.el); }

  async function addPair() {
    if (rows.some(r => !r.isComplete())) { toast('Each market needs an exchange and a symbol (a DEX: both tokens), or remove the row (✕)', 'bad'); return; }
    const r = await whileBusy(addBtn, () => act(() => api.pairs.add({base: base.value, quote: quote.value, markets: rows.map(x => x.toBody())}), 'Pair added'));
    if (r) { base.clear(); rows = []; render(marketsHost); detailId = r.id; load(); }
  }

  const life = lifecycle();
  async function load() {
    [pairs, exchanges, tokens] = await Promise.all([api.pairs.list(), api.exchanges.list(), api.tokens.list()]);
    drawPairs(); drawDetail();
  }

  function drawPairs() {
    showTable(pairsHost, {rows: pairs, empty: 'no pairs yet', columns: [
      {label: 'ID', key: 'id'}, {label: 'Pair', key: 'name', align: 'left'},
      {label: 'Exchanges', align: 'left', render: p => p.supported_exchanges.length ? Chips(p.supported_exchanges.map(i => Badge(exName(i)))) : '–'},
      {label: 'Markets', render: p => p.markets.length}, {label: 'Watchers', key: 'watchers'},
      actionsColumn(p => [
        Button({label: 'Markets', variant: 'secondary', size: 'sm', onClick: () => { detailId = p.id; drawDetail(); detail.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }}),
        adminOnly(Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => removePair(p)})),
      ]),
    ]});

  }

  async function removePair(p) {
    if (!await askConfirm(`Delete pair ${p.name}?\n\nThis also deletes its ${p.markets.length} market(s) and removes it from ${p.watchers} watchlist(s). This cannot be undone.`, 'Delete pair')) return;
    if (await act(() => api.pairs.remove(p.id), `${p.name} deleted`)) { if (detailId === p.id) detailId = null; load(); }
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
    const exchange = new SelectField({label: 'Exchange', options: exchangeOptions(), placeholder: '— choose —'});
    const type = new SelectField({label: 'Type', options: TYPES});
    const id = identity(exchange, type, data);
    const fee = new NumberField({label: 'Fee bps (blank = default)', min: 0, step: 0.5});
    const addMarket = async () => {
      if (!id.complete()) { toast('Choose an exchange and a symbol (a DEX: both tokens)', 'bad'); return; }
      const r = await act(() => api.pairs.addMarket(cur.id, {exchange_id: exchange.number, market_type: type.value, ...id.body(), fee_taker_bps: fee.number}), 'Market added');
      if (r) load();
    };
    const title = h('h2'), tableHost = h('div');
    render(detail, title, tableHost, h('div', {class: 'form-row form-row--spaced admin-only'}, exchange.el, type.el, ...id.els, fee.el, Button({label: 'Add market', onClick: addMarket})));
    return {id: first.id, update(p) {
      cur = p; title.textContent = `Markets of ${p.name}`;
      exchange.setOptions(exchangeOptions()); id.sync();
      showTable(tableHost, {rows: p.markets, empty: 'no markets', columns: [
        {label: 'ID', key: 'id'}, {label: 'Exchange', key: 'exchange', align: 'left'}, {label: 'Type', key: 'market_type'},
        {label: 'Symbol', align: 'left', render: m => h('code', {text: m.symbol_label})},
        {label: 'Taker fee bps', render: m => locked(new NumberField({min: 0, step: 0.5, value: m.fee_taker_bps}).onChange(e => saveMarket(m, {fee_taker_bps: +e.target.value}, 'Fee saved'))).el},
        {label: 'Enabled', render: m => locked(new CheckboxField({checked: m.enabled}).onChange(e => saveMarket(m, {enabled: e.target.checked}, e.target.checked ? 'Market enabled' : 'Market paused'))).el},
        actionsColumn(m => [
          Button({label: 'View live', variant: 'secondary', size: 'sm', onClick: () => ctx.openLive({pair: cur.id, market: m.id})}),
          adminOnly(Button({label: 'Remove', variant: 'danger', size: 'sm', onClick: () => removeMarket(m)})),
        ]),
      ]});
    }};
  }

  async function removeMarket(m) {
    if (!await askConfirm("Remove this market?\n\nWatchlists lose this exchange if it was the pair's last market there.", 'Remove market')) return;
    if (await act(() => api.markets.remove(m.id), 'Market removed')) load();
  }

  return {id: 'pairs', label: 'Pairs & markets', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['pairs', 'markets', 'exchanges', 'tokens'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
