import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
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
import { View } from '../../../core/view.js';
import { SettingsCard } from '../../../components/settings-card.js';

const parts = (text, els) => text.split(/\{(\w+)\}/).map((p, i) => i % 2 ? els[p] : p);      // text with {name} slots -> text and elements
const KINDS = ['cex', 'dex'].map(k => ({value: k, label: k}));

/** Exchanges the app knows. Adding one only creates the row; it needs an adapter in backend/engine/exchanges/ before pairs can use it. */
export class ExchangesView extends View {
  constructor() {
    super({id: 'exchanges', label: S.nav.tabs.admin.exchanges});
  let exchanges = [];
  const opened = new Set();                 // titles of the cards the user unfolded: kept across the redraws a push causes
  const fold = title => ({open: opened.has(title), onToggle: o => o ? opened.add(title) : opened.delete(title)});
  const tableHost = h('div'), limitsHost = h('div');
  const name = new TextField({label: S.common.label.name, placeholder: S.admin.exchanges.placeholder.name}), kind = new SelectField({label: S.common.label.kind, options: KINDS});
  const chain = new TextField({label: S.admin.exchanges.label.chain, placeholder: S.admin.exchanges.placeholder.chain});
  const base = new TextField({label: S.admin.exchanges.label.apiBase, placeholder: S.admin.exchanges.placeholder.apiBase, width: 'wide'});
  const form = Form({onSubmit: add}, name.el, kind.el, chain.el, base.el, Button({label: S.admin.exchanges.btn.addExchange, submit: true}));
  const el = h('section', {}, h('h1', {text: S.nav.tabs.admin.exchanges}), Card({title: S.common.label.exchanges}, tableHost),
    Card({title: S.admin.exchanges.title.addExchange, collapsible: fold(S.admin.exchanges.title.addExchange)}, form, h('p', {class: 'mut'}, parts(S.admin.exchanges.note.addExchange, {path: h('code', {text: 'backend/engine/exchanges/'})}))),
    limitsHost);

  const life = this.life;
  async function load() {
    const [list, all] = await Promise.all([api.exchanges.list(), api.settings.list()]); exchanges = list; draw();
    const sections = e => [
      all.some(s => s.key.startsWith(`sched.${e.name}.`)) ? SettingsCard({bare: true, title: S.admin.exchanges.title.budget, rows: all.filter(s => s.key.startsWith(`sched.${e.name}.`)), reload: load, saveLabel: fill(S.admin.exchanges.btn.saveBudget, {name: e.name}),
        intro: h('p', {class: 'mut'}, fill(S.admin.exchanges.note.budget, {name: e.name}))}) : null,
      all.some(s => s.key.startsWith(`dex.${e.name}.`)) ? SettingsCard({bare: true, title: S.admin.exchanges.title.dexQuotes, rows: all.filter(s => s.key.startsWith(`dex.${e.name}.`)), reload: load, saveLabel: fill(S.admin.exchanges.btn.saveDexQuotes, {name: e.name}),
        intro: h('p', {class: 'mut', text: fill(S.admin.exchanges.note.dexQuotes, {name: e.name})})}) : null,
      e.streamable ? SettingsCard({bare: true, title: S.admin.exchanges.title.websocketLimits, rows: all.filter(s => s.key.startsWith(`feed.${e.name}.`)), reload: load, saveLabel: fill(S.admin.exchanges.btn.saveWebsocketLimits, {name: e.name}),
        intro: h('p', {class: 'mut'}, fill(S.admin.exchanges.note.websocketLimits, {name: e.name}))}) : null,
    ].filter(Boolean);
    render(limitsHost, exchanges.map(e => [e, sections(e)]).filter(([, sec]) => sec.length).map(([e, sec]) => Card({title: e.name, collapsible: fold(e.name)}, sec)));
  }

  function draw() {
    showTable(tableHost, {rows: exchanges, empty: S.admin.exchanges.empty.exchanges, columns: [
      {label: S.admin.exchanges.col.id, key: 'id'}, {label: S.common.label.name, key: 'name', align: 'left'}, {label: S.common.label.kind, key: 'kind'}, {label: S.common.label.chain, render: e => e.chain ?? '–'},
      {label: S.admin.exchanges.col.apiBase, align: 'left', render: e => h('code', {text: e.api_base})},
      {label: S.admin.exchanges.col.fetcher, render: e => Badge(e.fetcher ? S.admin.exchanges.badge.ready : S.admin.exchanges.badge.missing, e.fetcher ? 'ok' : 'bad')},
      {label: S.admin.exchanges.col.canDo, align: 'left', render: e => e.capabilities?.length ? h('span', {class: 'chips'}, e.capabilities.map(c => Badge(c))) : '–'},
      {label: S.common.label.accounts, key: 'accounts_count'}, {label: S.common.label.markets, key: 'markets_count'},
      {label: S.admin.exchanges.col.websocket, render: e => e.streamable
        ? h('span', {class: 'chips'}, new CheckboxField({checked: e.stream_enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {stream_enabled: ev.target.checked})); load(); }).el, FeedState(e.name, e.stream_state, e.stream_reason))
        : h('span', {class: 'mut', text: S.admin.exchanges.msg.notSupported})},
      {label: S.common.label.enabled, render: e => new CheckboxField({checked: e.enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(e => [
        Button({label: S.admin.exchanges.btn.editUrl, variant: 'secondary', size: 'sm', onClick: () => editUrl(e)}),
        Button({label: S.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(e)}),
      ]),
    ]});

  }

  async function editUrl(e) {
    const u = await askInput(fill(S.admin.exchanges.prompt.apiBase, {name: e.name}), e.api_base, S.admin.exchanges.title.editApiUrl);
    if (u != null && await act(() => api.exchanges.patch(e.id, {api_base: u}), S.common.msg.saved)) load();
  }
  async function remove(e) {
    if (!await askConfirm(fill(S.admin.exchanges.confirm.delete, {name: e.name, accounts: e.accounts_count, markets: e.markets_count}), S.admin.exchanges.title.deleteExchange)) return;
    if (await act(() => api.exchanges.remove(e.id), fill(S.admin.exchanges.msg.deleted, {name: e.name}))) load();
  }
  async function add() {
    if (await act(() => api.exchanges.add({name: name.value, kind: kind.value, api_base: base.value, chain: kind.value === 'dex' ? chain.value : null}), S.admin.exchanges.msg.added)) { name.clear(); chain.clear(); base.clear(); load(); }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed(['exchanges'], () => load().catch(() => {}));
      life.live('state', {}, s => updateFeedStates(el, s.feeds?.exchanges));
    };
  }
}
