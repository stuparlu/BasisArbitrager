import { api } from '../../../api/index.js';
import { Badge, Chips } from '../../../components/badge.js';
import { Button, CloseButton, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable, showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm } from '../../../components/dialog.js';
import { CheckboxField, NumberField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form, FormRow } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { session } from '../../../core/session.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';

const TYPES = ['spot', 'perp', 'dex'].map(t => ({value: t, label: t}));
const SYMBOL_LABEL = 'Market symbol / token address';

const adminOnly = el => { el.classList.add('admin-only'); return el; };                       // hidden for normal users (the server refuses these writes anyway)
const locked = field => { if (!session.isAdmin) field.input.disabled = true; return field; };

/** One repeatable line of the "add pair" form: exchange, market type, symbol, remove. */
function marketRow(exchangeOptions, onRemove) {
  const exchange = new SelectField({label: 'Exchange', options: exchangeOptions, placeholder: '— choose —'});
  const type = new SelectField({label: 'Type', options: TYPES});
  const symbol = new TextField({label: SYMBOL_LABEL, width: 'sym'});
  const row = FormRow(exchange.el, type.el, symbol.el, CloseButton(() => { row.remove(); onRemove(row); }));
  return {el: row, exchange, type, symbol, isComplete: () => exchange.value !== '' && symbol.text !== '',
          toBody: () => ({exchange_id: exchange.number, market_type: type.value, market_symbol: symbol.text})};
}

/** Pairs and the markets (exchange + symbol) they trade on. */
export function createPairs(ctx) {
  let pairs = [], exchanges = [], detailId = null, rows = [];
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
    Card({title: 'Add pair', class: 'admin-only'}, addForm, Note('No markets are added by default: click "+ market" for each one. Each market is checked against its exchange before saving (Jupiter: token mint + swap route; Bybit: symbol exists). On a DEX the market symbol is the token mint address.')),
    Card({title: 'Pairs'}, pairsHost), detail);

  function addRow() { const r = marketRow(exchangeOptions(), gone => { rows = rows.filter(x => x.el !== gone); }); rows.push(r); marketsHost.append(r.el); }

  async function addPair() {
    if (rows.some(r => !r.isComplete())) { toast('Each market needs an exchange and a symbol, or remove the row (✕)', 'bad'); return; }
    const r = await whileBusy(addBtn, () => act(() => api.pairs.add({base: base.value, quote: quote.value, markets: rows.map(x => x.toBody())}), 'Pair added'));
    if (r) { base.clear(); rows = []; render(marketsHost); detailId = r.id; load(); }
  }

  const life = lifecycle();
  async function load() {
    [pairs, exchanges] = await Promise.all([api.pairs.list(), api.exchanges.list()]);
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
  function drawDetail() {
    const p = pairs.find(x => x.id === detailId);
    detail.hidden = !p; if (!p) { render(detail); return; }
    const saveMarket = async (m, body, okMsg) => { await act(() => api.markets.patch(m.id, body), okMsg); load(); };
    const exchange = new SelectField({label: 'Exchange', options: exchangeOptions(), placeholder: '— choose —'});
    const type = new SelectField({label: 'Type', options: TYPES});
    const symbol = new TextField({label: SYMBOL_LABEL, width: 'sym'});
    const fee = new NumberField({label: 'Fee bps (blank = default)', min: 0, step: 0.5});
    const addMarket = async () => {
      if (exchange.number == null) { toast('Choose an exchange', 'bad'); return; }
      const r = await act(() => api.pairs.addMarket(p.id, {exchange_id: exchange.number, market_type: type.value, market_symbol: symbol.value, fee_taker_bps: fee.number}), 'Market added');
      if (r) load();
    };
    render(detail, h('h2', {text: `Markets of ${p.name}`}),
      DataTable({rows: p.markets, empty: 'no markets', columns: [
        {label: 'ID', key: 'id'}, {label: 'Exchange', key: 'exchange', align: 'left'}, {label: 'Type', key: 'market_type'},
        {label: 'Symbol', align: 'left', render: m => h('code', {text: m.market_symbol})},
        {label: 'Taker fee bps', render: m => locked(new NumberField({min: 0, step: 0.5, value: m.fee_taker_bps}).onChange(e => saveMarket(m, {fee_taker_bps: +e.target.value}, 'Fee saved'))).el},
        {label: 'Enabled', render: m => locked(new CheckboxField({checked: m.enabled}).onChange(e => saveMarket(m, {enabled: e.target.checked}, e.target.checked ? 'Market enabled' : 'Market paused'))).el},
        actionsColumn(m => [
          Button({label: 'View live', variant: 'secondary', size: 'sm', onClick: () => ctx.openLive({pair: p.id, market: m.id})}),
          adminOnly(Button({label: 'Remove', variant: 'danger', size: 'sm', onClick: () => removeMarket(m)})),
        ]),
      ]}),
      h('div', {class: 'form-row form-row--spaced admin-only'}, exchange.el, type.el, symbol.el, fee.el, Button({label: 'Add market', onClick: addMarket})));
  }

  async function removeMarket(m) {
    if (!await askConfirm("Remove this market?\n\nWatchlists lose this exchange if it was the pair's last market there.", 'Remove market')) return;
    if (await act(() => api.markets.remove(m.id), 'Market removed')) load();
  }

  return {id: 'pairs', label: 'Pairs & markets', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['pairs', 'markets', 'exchanges'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
