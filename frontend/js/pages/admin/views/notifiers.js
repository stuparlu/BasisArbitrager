import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Button } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm } from '../../../components/feedback/dialog.js';
import { CheckboxField, PasswordField, SelectField, TextField } from '../../../components/inputs/fields/index.js';
import { Form } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title } from '../../../common/format/index.js';

/* A service's config fields are named by their API key: a static map, so every S.* key used here is a reference the string check sees. */
const FIELD_LABELS = {
  host: S.labels.admin.notifiers.field.host, port: S.labels.admin.notifiers.field.port,
  security: S.labels.admin.notifiers.field.security, username: S.labels.admin.notifiers.field.username,
  password: S.labels.admin.notifiers.field.password, from: S.labels.admin.notifiers.field.from,
};

/** One input for a service config key: a password box for a secret, a select when the handler fixes the values, else a text box. */
function configInput(descriptor, key, value = '') {
  const label = FIELD_LABELS[key] ?? key;
  if (descriptor.secrets.includes(key)) return new PasswordField({label, width: 'mid', placeholder: S.placeholders.admin.notifiers.placeholder.secret});
  if (descriptor.choices[key]) return new SelectField({label, width: 'mid', options: descriptor.choices[key].map(v => ({value: v, label: title(v)})), value: value || null});
  return new TextField({label, width: 'mid', value});
}

/** Admin > Notifiers: the notification transports — a name, a service and that service's connection settings (never a recipient:
 *  every user adds their own addresses on their settings page). The add form builds its inputs from the chosen service's descriptor,
 *  so a second service needs no form code. */
export class NotifiersView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.notifiers, label: S.titles.nav.tabs.admin.notifiers});
  let notifiers = [], services = [], configId = null;
  let addFields = new Map(), configFields = new Map();
  const tableHost = h('div'), addHost = h('div');
  const configCard = Card({hidden: true});
  const name = new TextField({label: S.labels.common.label.name, width: 'wide'});
  const serviceField = new SelectField({label: S.labels.admin.notifiers.label.service, placeholder: S.placeholders.common.choose}).onChange(() => drawAddFields());
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.notifiers}),
    Card({title: S.titles.admin.notifiers.title.notifiers}, tableHost, Note(S.notes.admin.notifiers.note.delete)),
    configCard,
    Card({title: S.titles.admin.notifiers.title.addNotifier},
      Form({onSubmit: add}, name.el, serviceField.el, addHost, Button({label: S.buttons.admin.notifiers.btn.addNotifier, submit: true})),
      Note(S.notes.admin.notifiers.note.add)));

  const life = this.life;
  const descriptor = value => services.find(d => d.service === value);

  function fieldSet(d, values = {}) {
    const fields = new Map(), host = h('div', {class: 'row'});
    for (const key of d.fields) { const input = configInput(d, key, values[key] ?? ''); fields.set(key, input); host.append(input.el); }
    return {host, fields};
  }

  function typedValues(fields) {
    const out = {};
    fields.forEach((input, key) => { const v = String(input.text ?? input.value).trim(); if (v) out[key] = v; });
    return out;
  }

  async function load() {
    [notifiers, services] = await Promise.all([api.notifiers.list(), api.notifiers.services()]);
    serviceField.setOptions(services.map(d => ({value: d.service, label: title(d.service)})), {keep: false});
    drawTable(); drawAddFields(); drawConfigCard();
  }

  function drawTable() {
    showTable(tableHost, {rows: notifiers, empty: S.empty.admin.notifiers.empty.notifiers, columns: [
      {label: S.titles.admin.notifiers.col.id, key: 'id'},
      {label: S.labels.common.label.name, key: 'name', align: 'left'},
      {label: S.labels.admin.notifiers.label.service, align: 'left', render: n => title(n.service)},
      {label: S.labels.common.label.users, key: 'users_count'},
      {label: S.labels.common.label.enabled, render: n => new CheckboxField({checked: n.enabled}).onChange(async ev => { await act(() => api.notifiers.patch(n.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(n => [
        Button({label: S.buttons.admin.notifiers.btn.config, variant: 'secondary', size: 'sm', onClick: () => { configId = n.id; drawConfigCard(); configCard.scrollIntoView?.({behavior: 'smooth', block: 'nearest'}); }}),
        Button({label: S.buttons.admin.notifiers.btn.test, variant: 'secondary', size: 'sm', onClick: () => testNotifier(n)}),
        Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(n)}),
      ]),
    ]});
  }

  function drawAddFields() {
    const d = descriptor(serviceField.value);
    addFields = new Map();
    if (!d) { render(addHost); return; }
    const set = fieldSet(d); addFields = set.fields;
    render(addHost, set.host);
  }

  function drawConfigCard() {
    const n = notifiers.find(x => x.id === configId);
    configCard.hidden = !n; configFields = new Map();
    if (!n) { render(configCard); return; }
    const d = descriptor(n.service), set = d ? fieldSet(d, n.config) : null;
    if (set) configFields = set.fields;
    render(configCard, h('h2', {text: fill(S.titles.admin.notifiers.title.config, {name: n.name})}), set ? set.host : null,
      h('div', {class: 'row'},
        Button({label: S.buttons.common.btn.save, disabled: !set, onClick: () => saveConfig(n)}),
        Button({label: S.buttons.common.btn.cancel, variant: 'secondary', onClick: () => { configId = null; drawConfigCard(); }})));
  }

  async function saveConfig(n) {
    if (await act(() => api.notifiers.setConfig(n.id, typedValues(configFields)), S.messages.admin.notifiers.msg.configSaved)) { configId = null; load(); }
  }

  async function testNotifier(n) {
    const r = await act(() => api.notifiers.test(n.id));
    if (r) toast(r.detail, r.ok ? 'good' : 'bad');
  }

  async function remove(n) {
    if (!await askConfirm(fill(S.messages.admin.notifiers.confirm.delete, {name: n.name, users: n.users_count}), S.titles.admin.notifiers.title.deleteNotifier)) return;
    if (await act(() => api.notifiers.remove(n.id), fill(S.messages.admin.notifiers.msg.deleted, {name: n.name}))) { if (configId === n.id) configId = null; load(); }
  }

  async function add() {
    const d = descriptor(serviceField.value);
    if (!name.text || !d) { toast(S.messages.admin.notifiers.msg.needName, 'bad'); return; }
    if (await act(() => api.notifiers.add({name: name.text, service: d.service, config: typedValues(addFields)}), S.messages.admin.notifiers.msg.added)) {
      name.clear(); serviceField.value = ''; drawAddFields(); load();
    }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.notifiers], () => load().catch(() => {}));
    };
  }
}
