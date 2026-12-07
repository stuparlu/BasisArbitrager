import { api } from '../../../api/index.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm } from '../../../components/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';

/** Tokens a DEX trades. A token is added by address: the DEX of that chain says whether it is real and gives symbol and decimals.
 *  Which tokens fit which pair is the user's business; the pair form only offers the tokens on the chain of the chosen exchange. */
export function createTokens() {
  let tokens = [], exchanges = [];
  const tableHost = h('div');
  const dex = new SelectField({label: 'Look up at', placeholder: '— choose —'});
  const address = new TextField({label: 'Token address', placeholder: 'mint / contract address', width: 'wide'});
  const addBtn = Button({label: 'Add token', submit: true});
  const el = h('section', {}, h('h1', {text: 'Tokens'}), Card({title: 'Tokens'}, tableHost,
      Note('Deleting a token also deletes every market that trades it, with its stored prices.')),
    Card({title: 'Add token'}, Form({onSubmit: add}, dex.el, address.el, addBtn),
      Note('The address is checked at the chosen DEX and nowhere else: it must be a real token there; symbol and decimals are filled in from it. The token belongs to that DEX\'s chain.')));

  const life = lifecycle();
  async function load() {
    [tokens, exchanges] = await Promise.all([api.tokens.list(), api.exchanges.list()]);
    dex.setOptions(exchanges.filter(e => e.kind === 'dex' && e.chain && e.enabled).map(e => ({value: e.id, label: `${e.name} (${e.chain})`})));
    draw();
  }

  function draw() {
    showTable(tableHost, {rows: tokens, empty: 'no tokens yet', columns: [
      {label: 'ID', key: 'id'}, {label: 'Chain', key: 'chain', align: 'left'}, {label: 'Symbol', key: 'symbol', align: 'left'},
      {label: 'Address', align: 'left', render: t => h('code', {text: t.address, title: t.address})},
      {label: 'Decimals', key: 'decimals'}, {label: 'Markets', key: 'markets_count'},
      {label: 'Enabled', render: t => new CheckboxField({checked: t.enabled}).onChange(async ev => { await act(() => api.tokens.patch(t.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(t => Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(t)})),
    ]});
  }

  async function remove(t) {
    if (!await askConfirm(`Delete token ${t.symbol} (${t.chain})?\n\nThis also deletes the ${t.markets_count} market(s) that trade it, with their stored prices. This cannot be undone.`, 'Delete token')) return;
    if (await act(() => api.tokens.remove(t.id), `${t.symbol} deleted`)) load();
  }

  async function add() {
    const ex = exchanges.find(e => e.id === dex.number);
    if (!ex || !address.text) { toast('Choose the DEX that looks the token up and enter the token address', 'bad'); return; }
    if (await act(() => api.tokens.add({chain: ex.chain, exchange_id: ex.id, address: address.text}), 'Token added')) { address.clear(); load(); }
  }

  return {id: 'tokens', label: 'Tokens', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['tokens', 'exchanges'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
