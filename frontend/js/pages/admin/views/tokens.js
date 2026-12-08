import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm } from '../../../components/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h } from '../../../core/dom.js';
import { View } from '../../../core/view.js';

/** Tokens a DEX trades. A token is added by address: the DEX of that chain says whether it is real and gives symbol and decimals.
 *  Which tokens fit which pair is the user's business; the pair form only offers the tokens on the chain of the chosen exchange. */
export class TokensView extends View {
  constructor() {
    super({id: 'tokens', label: S.nav.tabs.admin.tokens});
  let tokens = [], exchanges = [];
  const tableHost = h('div');
  const dex = new SelectField({label: S.admin.tokens.label.lookUpAt, placeholder: S.common.choose});
  const address = new TextField({label: S.admin.tokens.label.address, placeholder: S.admin.tokens.placeholder.address, width: 'wide'});
  const addBtn = Button({label: S.admin.tokens.btn.addToken, submit: true});
  const el = h('section', {}, h('h1', {text: S.nav.tabs.admin.tokens}), Card({title: S.admin.tokens.title.tokens}, tableHost,
      Note(S.admin.tokens.note.delete)),
    Card({title: S.admin.tokens.title.addToken}, Form({onSubmit: add}, dex.el, address.el, addBtn),
      Note(S.admin.tokens.note.add)));

  const life = this.life;
  async function load() {
    [tokens, exchanges] = await Promise.all([api.tokens.list(), api.exchanges.list()]);
    dex.setOptions(exchanges.filter(e => e.kind === 'dex' && e.chain && e.enabled).map(e => ({value: e.id, label: `${e.name} (${e.chain})`})));
    draw();
  }

  function draw() {
    showTable(tableHost, {rows: tokens, empty: S.admin.tokens.empty.tokens, columns: [
      {label: S.admin.tokens.col.id, key: 'id'}, {label: S.common.label.chain, key: 'chain', align: 'left'}, {label: S.common.label.symbol, key: 'symbol', align: 'left'},
      {label: S.admin.tokens.col.address, align: 'left', render: t => h('code', {text: t.address, title: t.address})},
      {label: S.admin.tokens.col.decimals, key: 'decimals'}, {label: S.common.label.markets, key: 'markets_count'},
      {label: S.common.label.enabled, render: t => new CheckboxField({checked: t.enabled}).onChange(async ev => { await act(() => api.tokens.patch(t.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(t => Button({label: S.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(t)})),
    ]});
  }

  async function remove(t) {
    if (!await askConfirm(fill(S.admin.tokens.confirm.delete, {symbol: t.symbol, chain: t.chain, n: t.markets_count}), S.admin.tokens.title.deleteToken)) return;
    if (await act(() => api.tokens.remove(t.id), fill(S.admin.tokens.msg.deleted, {symbol: t.symbol}))) load();
  }

  async function add() {
    const ex = exchanges.find(e => e.id === dex.number);
    if (!ex || !address.text) { toast(S.admin.tokens.msg.needBoth, 'bad'); return; }
    if (await act(() => api.tokens.add({chain: ex.chain, exchange_id: ex.id, address: address.text}), S.admin.tokens.msg.added)) { address.clear(); load(); }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed(['tokens', 'exchanges'], () => load().catch(() => {}));
    };
  }
}
