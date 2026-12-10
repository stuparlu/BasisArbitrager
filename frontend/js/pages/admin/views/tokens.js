import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Button } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm } from '../../../components/feedback/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/inputs/fields/index.js';
import { Form } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title } from '../../../common/format/index.js';

/** Tokens a DEX trades. A token is added by address: the DEX of that chain says whether it is real and gives symbol and decimals.
 *  Which tokens fit which pair is the user's business; the pair form only offers the tokens on the chain of the chosen exchange. */
export class TokensView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.tokens, label: S.titles.nav.tabs.admin.tokens});
  let tokens = [], exchanges = [];
  const tableHost = h('div');
  const dex = new SelectField({label: S.labels.admin.tokens.label.lookUpAt, placeholder: S.placeholders.common.choose});
  const address = new TextField({label: S.labels.admin.tokens.label.address, placeholder: S.placeholders.admin.tokens.placeholder.address, width: 'wide'});
  const addBtn = Button({label: S.buttons.admin.tokens.btn.addToken, submit: true});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.tokens}), Card({title: S.titles.admin.tokens.title.tokens}, tableHost,
      Note(S.notes.admin.tokens.note.delete)),
    Card({title: S.titles.admin.tokens.title.addToken}, Form({onSubmit: add}, dex.el, address.el, addBtn),
      Note(S.notes.admin.tokens.note.add)));

  const life = this.life;
  async function load() {
    [tokens, exchanges] = await Promise.all([api.tokens.list(), api.exchanges.list()]);
    dex.setOptions(exchanges.filter(e => e.kind === VocabularyLiterals.KIND_VALUES.dex && e.chain && e.enabled).map(e => ({value: e.id, label: `${title(e.name)} (${title(e.chain)})`})));
    draw();
  }

  function draw() {
    showTable(tableHost, {rows: tokens, empty: S.empty.admin.tokens.empty.tokens, columns: [
      {label: S.titles.admin.tokens.col.id, key: 'id'}, {label: S.labels.common.label.chain, align: 'left', render: t => title(t.chain)}, {label: S.labels.common.label.symbol, key: 'symbol', align: 'left'},
      {label: S.titles.admin.tokens.col.address, align: 'left', render: t => h('code', {text: t.address, title: t.address})},
      {label: S.titles.admin.tokens.col.decimals, key: 'decimals'}, {label: S.labels.common.label.markets, key: 'markets_count'},
      {label: S.labels.common.label.enabled, render: t => new CheckboxField({checked: t.enabled}).onChange(async ev => { await act(() => api.tokens.patch(t.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(t => Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(t)})),
    ]});
  }

  async function remove(t) {
    if (!await askConfirm(fill(S.messages.admin.tokens.confirm.delete, {symbol: t.symbol, chain: t.chain, n: t.markets_count}), S.titles.admin.tokens.title.deleteToken)) return;
    if (await act(() => api.tokens.remove(t.id), fill(S.messages.admin.tokens.msg.deleted, {symbol: t.symbol}))) load();
  }

  async function add() {
    const ex = exchanges.find(e => e.id === dex.number);
    if (!ex || !address.text) { toast(S.messages.admin.tokens.msg.needBoth, 'bad'); return; }
    if (await act(() => api.tokens.add({chain: ex.chain, exchange_id: ex.id, address: address.text}), S.messages.admin.tokens.msg.added)) { address.clear(); load(); }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.tokens, VocabularyLiterals.CHANGED.exchanges], () => load().catch(() => {}));
    };
  }
}
