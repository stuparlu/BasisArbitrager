import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Badge } from '../../../components/primitives/badge.js';
import { Button } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm, askInput } from '../../../components/feedback/dialog.js';
import { CheckboxField, SelectField, TextField } from '../../../components/inputs/fields/index.js';
import { Form } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { SettingsCard } from '../../../components/display/settings-card.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title, kind } from '../../../common/format/index.js';

const parts = (text, els) => text.split(/\{(\w+)\}/).map((p, i) => i % 2 ? els[p] : p);      // text with {name} slots -> text and elements
const KINDS = Object.values(VocabularyLiterals.KIND_VALUES).map(v => ({value: v, label: kind(v)}));   // shown as CEX / DEX, sent as cex / dex

/** Exchanges the app knows. Adding one only creates the row; it needs an adapter in backend/engine/exchanges/ before pairs can use it. */
export class ExchangesView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.exchanges, label: S.titles.nav.tabs.admin.exchanges});
  let exchanges = [];
  const opened = new Set();                 // titles of the cards the user unfolded: kept across the redraws a push causes
  const fold = label => ({open: opened.has(label), onToggle: o => o ? opened.add(label) : opened.delete(label)});
  const tableHost = h('div'), limitsHost = h('div');
  const name = new TextField({label: S.labels.common.label.name, placeholder: S.placeholders.admin.exchanges.placeholder.name}), kindField = new SelectField({label: S.labels.common.label.kind, options: KINDS});
  const chain = new TextField({label: S.labels.admin.exchanges.label.chain, placeholder: S.placeholders.admin.exchanges.placeholder.chain});
  const base = new TextField({label: S.labels.admin.exchanges.label.apiBase, placeholder: S.placeholders.admin.exchanges.placeholder.apiBase, width: 'wide'});
  const form = Form({onSubmit: add}, name.el, kindField.el, chain.el, base.el, Button({label: S.buttons.admin.exchanges.btn.addExchange, submit: true}));
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.exchanges}), Card({title: S.labels.common.label.exchanges}, tableHost),
    Card({title: S.titles.admin.exchanges.title.addExchange, collapsible: fold(S.titles.admin.exchanges.title.addExchange)}, form, h('p', {class: 'mut'}, parts(S.notes.admin.exchanges.note.addExchange, {path: h('code', {text: 'backend/engine/exchanges/'})}))),
    limitsHost);

  const life = this.life;
  async function load() {
    const [list, all] = await Promise.all([api.exchanges.list(), api.settings.list()]); exchanges = list; draw();
    const sections = e => [
      all.some(s => s.key.startsWith(`sched.${e.name}.`)) ? SettingsCard({bare: true, title: S.titles.admin.exchanges.title.budget, rows: all.filter(s => s.key.startsWith(`sched.${e.name}.`)), reload: load, saveLabel: fill(S.buttons.admin.exchanges.btn.saveBudget, {name: e.name}),
        intro: h('p', {class: 'mut'}, fill(S.notes.admin.exchanges.note.budget, {name: e.name}))}) : null,
      all.some(s => s.key.startsWith(`dex.${e.name}.`)) ? SettingsCard({bare: true, title: S.titles.admin.exchanges.title.dexQuotes, rows: all.filter(s => s.key.startsWith(`dex.${e.name}.`)), reload: load, saveLabel: fill(S.buttons.admin.exchanges.btn.saveDexQuotes, {name: e.name}),
        intro: h('p', {class: 'mut', text: fill(S.notes.admin.exchanges.note.dexQuotes, {name: e.name})})}) : null,
    ].filter(Boolean);
    render(limitsHost, exchanges.map(e => [e, sections(e)]).filter(([, sec]) => sec.length).map(([e, sec]) => Card({title: e.name, collapsible: fold(e.name)}, sec)));
  }

  function draw() {
    showTable(tableHost, {rows: exchanges, empty: S.empty.admin.exchanges.empty.exchanges, columns: [
      {label: S.titles.admin.exchanges.col.id, key: 'id'}, {label: S.labels.common.label.name, align: 'left', render: e => title(e.name)}, {label: S.labels.common.label.kind, render: e => kind(e.kind)}, {label: S.labels.common.label.chain, render: e => e.chain ?? S.labels.core.format.none},
      {label: S.titles.admin.exchanges.col.apiBase, align: 'left', render: e => h('code', {text: e.api_base})},
      {label: S.titles.admin.exchanges.col.fetcher, render: e => Badge(e.fetcher ? S.badges.admin.exchanges.badge.ready : S.badges.admin.exchanges.badge.missing, e.fetcher ? 'ok' : 'bad')},
      {label: S.titles.admin.exchanges.col.canDo, align: 'left', render: e => e.capabilities?.length ? h('span', {class: 'chips'}, e.capabilities.map(c => Badge(c))) : S.labels.core.format.none},
      {label: S.labels.common.label.accounts, key: 'accounts_count'}, {label: S.labels.common.label.markets, key: 'markets_count'},
      {label: S.labels.common.label.enabled, render: e => new CheckboxField({checked: e.enabled}).onChange(async ev => { await act(() => api.exchanges.patch(e.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(e => [
        Button({label: S.buttons.admin.exchanges.btn.editUrl, variant: 'secondary', size: 'sm', onClick: () => editUrl(e)}),
        Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(e)}),
      ]),
    ]});

  }

  async function editUrl(e) {
    const u = await askInput(fill(S.messages.admin.exchanges.prompt.apiBase, {name: e.name}), e.api_base, S.titles.admin.exchanges.title.editApiUrl);
    if (u != null && await act(() => api.exchanges.patch(e.id, {api_base: u}), S.messages.common.msg.saved)) load();
  }
  async function remove(e) {
    if (!await askConfirm(fill(S.messages.admin.exchanges.confirm.delete, {name: e.name, accounts: e.accounts_count, markets: e.markets_count}), S.titles.admin.exchanges.title.deleteExchange)) return;
    if (await act(() => api.exchanges.remove(e.id), fill(S.messages.admin.exchanges.msg.deleted, {name: e.name}))) load();
  }
  async function add() {
    if (await act(() => api.exchanges.add({name: name.value, kind: kindField.value, api_base: base.value, chain: kindField.value === VocabularyLiterals.KIND_VALUES.dex ? chain.value : null}), S.messages.admin.exchanges.msg.added)) { name.clear(); chain.clear(); base.clear(); load(); }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.exchanges], () => load().catch(() => {}));
    };
  }
}
