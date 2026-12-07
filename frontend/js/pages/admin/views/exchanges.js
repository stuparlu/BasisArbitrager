import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm, askInput } from '../../../components/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { FeedState, updateFeedStates } from '../../../components/feed-state.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { SettingsCard } from '../../../components/settings-card.js';

const KINDS = ['cex', 'dex'].map(k => ({value: k, label: k}));

/** Exchanges the app knows. Adding one only creates the row; it needs an adapter in backend/engine/exchanges/ before pairs can use it. */
export function createExchanges() {
  let exchanges = [];
  const opened = new Set();                 // titles of the cards the user unfolded: kept across the redraws a push causes
  const fold = title => ({open: opened.has(title), onToggle: o => o ? opened.add(title) : opened.delete(title)});
  const tableHost = h('div'), limitsHost = h('div');
  const name = new TextField({label: 'Name', placeholder: 'okx'}), kind = new SelectField({label: 'Kind', options: KINDS});
  const chain = new TextField({label: 'Chain (dex only)', placeholder: 'solana'});
  const base = new TextField({label: 'API base URL', placeholder: 'https://www.okx.com', width: 'wide'});
  const form = Form({onSubmit: add}, name.el, kind.el, chain.el, base.el, Button({label: 'Add exchange', submit: true}));
  const el = h('section', {}, h('h1', {text: 'Exchanges'}), Card({title: 'Exchanges'}, tableHost),
    Card({title: 'Add exchange', collapsible: fold('Add exchange')}, form, h('p', {class: 'mut'}, 'Adding an exchange only creates the row. A dex also names its chain (solana, ethereum, ...): the tokens of its markets live on that chain. It needs an adapter in ', h('code', {text: 'backend/engine/exchanges/'}), ' before pairs can use it. The Websocket switch streams that exchange\'s quotes instead of fetching them; it also needs the feed master switch (Admin > Overview) and a running collector. Each exchange has its own card below: request budget and websocket limits.')),
    limitsHost);

  const life = lifecycle();
  async function load() {
    const [list, all] = await Promise.all([api.exchanges.list(), api.settings.list()]); exchanges = list; draw();
    const sections = e => [
      all.some(s => s.key.startsWith(`sched.${e.name}.`)) ? SettingsCard({bare: true, title: 'Request budget (REST)', rows: all.filter(s => s.key.startsWith(`sched.${e.name}.`)), reload: load, saveLabel: `Save ${e.name} budget`,
        intro: h('p', {class: 'mut'}, `How hard the collector may call ${e.name} over REST: requests per second (spent every cycle, stalest quotes first) and calls in flight at once. Markets that do not fit the budget wait for the next cycle.`)}) : null,
      all.some(s => s.key.startsWith(`dex.${e.name}.`)) ? SettingsCard({bare: true, title: 'DEX quotes', rows: all.filter(s => s.key.startsWith(`dex.${e.name}.`)), reload: load, saveLabel: `Save ${e.name} quote settings`,
        intro: h('p', {class: 'mut', text: `How ${e.name} swap quotes are made: the size of the two quotes behind a market's bid and ask, the size probed when a market is added, and the retry rules.`})}) : null,
      e.streamable ? SettingsCard({bare: true, title: 'Websocket limits', rows: all.filter(s => s.key.startsWith(`feed.${e.name}.`)), reload: load, saveLabel: `Save ${e.name} websocket limits`,
        intro: h('p', {class: 'mut'}, `Rules of the ${e.name} websocket (streams per connection, message pace, ping, reconnect age, how many markets and live books may stream). Change them here when the exchange changes its limits; they apply at once.`)}) : null,
    ].filter(Boolean);
    render(limitsHost, exchanges.map(e => [e, sections(e)]).filter(([, sec]) => sec.length).map(([e, sec]) => Card({title: e.name, collapsible: fold(e.name)}, sec)));
  }

  function draw() {
    showTable(tableHost, {rows: exchanges, empty: 'no exchanges', columns: [
      {label: 'ID', key: 'id'}, {label: 'Name', key: 'name', align: 'left'}, {label: 'Kind', key: 'kind'}, {label: 'Chain', render: e => e.chain ?? '–'},
      {label: 'API base', align: 'left', render: e => h('code', {text: e.api_base})},
      {label: 'Fetcher', render: e => Badge(e.fetcher ? 'ready' : 'missing', e.fetcher ? 'ok' : 'bad')},
      {label: 'Can do', align: 'left', render: e => e.capabilities?.length ? h('span', {class: 'chips'}, e.capabilities.map(c => Badge(c))) : '–'},
      {label: 'Accounts', key: 'accounts_count'}, {label: 'Markets', key: 'markets_count'},
      {label: 'Websocket', render: e => e.streamable
        ? h('span', {class: 'chips'}, new CheckboxField({checked: e.stream_enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {stream_enabled: ev.target.checked})); load(); }).el, FeedState(e.name, e.stream_state, e.stream_reason))
        : h('span', {class: 'mut', text: 'not supported'})},
      {label: 'Enabled', render: e => new CheckboxField({checked: e.enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(e => [
        Button({label: 'Edit URL', variant: 'secondary', size: 'sm', onClick: () => editUrl(e)}),
        Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(e)}),
      ]),
    ]});

  }

  async function editUrl(e) {
    const u = await askInput(`API base URL for ${e.name}:`, e.api_base, 'Edit API URL');
    if (u != null && await act(() => api.exchanges.patch(e.id, {api_base: u}), 'Saved')) load();
  }
  async function remove(e) {
    if (!await askConfirm(`Delete exchange "${e.name}"?\n\nThis also deletes ${e.accounts_count} account(s) with their credentials and ${e.markets_count} market(s), and removes it from watchlists. This cannot be undone.`, 'Delete exchange')) return;
    if (await act(() => api.exchanges.remove(e.id), `${e.name} deleted`)) load();
  }
  async function add() {
    if (await act(() => api.exchanges.add({name: name.value, kind: kind.value, api_base: base.value, chain: kind.value === 'dex' ? chain.value : null}), 'Exchange added')) { name.clear(); chain.clear(); base.clear(); load(); }
  }

  return {id: 'exchanges', label: 'Exchanges', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['exchanges'], () => load().catch(() => {})); life.live('state', {}, s => updateFeedStates(el, s.feeds?.exchanges)); }, hide() { life.stop(); }};
}
