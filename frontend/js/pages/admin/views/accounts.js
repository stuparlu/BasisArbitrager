import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Badge, Chips } from '../../../components/primitives/badge.js';
import { Button, CloseButton, whileBusy } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm } from '../../../components/feedback/dialog.js';
import { CheckboxField, PasswordField, SelectField, TextField } from '../../../components/inputs/fields/index.js';
import { Form, FormRow } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { session } from '../../../core/state/session.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';
import { title } from '../../../common/format/index.js';

const parts = (text, els) => text.split(/\{(\w+)\}/).map((p, i) => i % 2 ? els[p] : p);      // text with {name} slots -> text and elements
/** One key/value line of the credentials form. The value box is a password field and is never prefilled. */
function credentialRow() {
  const key = new TextField({label: S.labels.admin.accounts.label.keyName, placeholder: S.placeholders.admin.accounts.placeholder.apiKey, width: 'mid'}), value = new PasswordField({label: S.labels.common.label.value, width: 'mid'});
  const el = FormRow(key.el, value.el, CloseButton(() => el.remove()));
  return {el, key, value};
}

/** Accounts on exchanges and the NAMES of their stored credentials (values are never returned by the API). */
export class AccountsView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.accounts, label: S.titles.nav.tabs.admin.accounts});
  let accounts = [], users = [], exchanges = [], credId = null, credRows = [];
  const scope = h('span', {class: 'mut'}), tableHost = h('div'), credCard = Card({hidden: true});
  const showAll = new CheckboxField({label: S.labels.admin.accounts.label.showAll, class: 'admin-only'}).onChange(() => load());
  const user = new SelectField({label: S.labels.admin.accounts.label.user}), exchange = new SelectField({label: S.labels.common.label.exchange});
  const label = new TextField({label: S.labels.admin.accounts.label.label, placeholder: S.placeholders.admin.accounts.placeholder.label}), demo = new CheckboxField({label: S.labels.admin.accounts.label.demo});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.accounts}),
    Card({title: S.labels.common.label.accounts, meta: scope}, h('div', {class: 'row'}, showAll.el), tableHost,
      Note(S.notes.admin.accounts.note.accounts)),
    credCard,
    Card({title: S.titles.admin.accounts.title.addAccount}, Form({onSubmit: add}, user.el, exchange.el, label.el, demo.el, Button({label: S.buttons.admin.accounts.btn.addAccount, submit: true}))));

  const life = this.life;
  async function load() {
    const all = showAll.value;
    [accounts, users, exchanges] = await Promise.all([api.accounts.list(all || session.activeId == null ? null : session.activeId), session.refreshUsers(), api.exchanges.list()]);
    scope.textContent = all ? S.messages.admin.accounts.msg.scopeAll : session.user ? fill(S.messages.admin.accounts.msg.scopeUser, {name: session.user.username}) : '';
    drawTable();
    user.setOptions(users.map(u => ({value: u.id, label: u.username})), {keep: false}); if (session.activeId != null) user.value = session.activeId;
    exchange.setOptions(exchanges.map(e => ({value: e.id, label: title(e.name)})));
    drawCredForm();
  }

  function drawTable() {
    showTable(tableHost, {rows: accounts, empty: S.empty.admin.accounts.empty.accounts, columns: [
      {label: S.titles.admin.accounts.col.id, key: 'id'}, {label: S.titles.admin.accounts.col.user, key: 'user', align: 'left'}, {label: S.labels.common.label.exchange, align: 'left', render: a => title(a.exchange)}, {label: S.titles.admin.accounts.col.label, key: 'label', align: 'left'},
      {label: S.titles.admin.accounts.col.mode, render: a => Badge(a.is_demo ? S.badges.admin.accounts.badge.demo : S.badges.admin.accounts.badge.live)},
      {label: S.titles.admin.accounts.col.storedKeys, align: 'left', render: a => a.credential_keys.length
        ? Chips(a.credential_keys.map(k => Badge([k + ' ', Button({label: S.buttons.admin.accounts.btn.removeKey, variant: 'link', size: 'sm', title: S.messages.admin.accounts.tip.removeKey, onClick: () => removeKey(a, k)})], 'ok')))
        : Chips(Badge(S.badges.admin.accounts.badge.none, 'bad'))},
      {label: S.labels.common.label.enabled, render: a => new CheckboxField({checked: a.enabled}).onChange(async ev => { await act(() => api.accounts.patch(a.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(a => {
        const test = Button({label: S.buttons.admin.accounts.btn.test, variant: 'secondary', size: 'sm', disabled: !a.credential_keys.length, onClick: () => testAccount(a, test)});
        return [Button({label: S.buttons.admin.accounts.btn.setCredentials, size: 'sm', onClick: () => { credId = a.id; drawCredForm(); credCard.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }}),
                test, Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(a)})];
      }),
    ]});

  }

  function drawCredForm() {
    const a = accounts.find(x => x.id === credId);
    credCard.hidden = !a; if (!a) { render(credCard); return; }
    const rows = h('div'); credRows = [];
    const addKey = () => { const r = credentialRow(); credRows.push(r); rows.append(r.el); };
    const save = async () => {
      const live = credRows.filter(r => r.el.isConnected);
      if (!live.length) { toast(S.messages.admin.accounts.msg.addKeyFirst, 'bad'); return; }
      const creds = {}; live.forEach(r => { const k = r.key.text, v = r.value.value; if (k && v) creds[k] = v; });
      if (await act(() => api.accounts.setCredentials(a.id, creds), S.messages.admin.accounts.msg.credSaved)) { credId = null; load(); }
    };
    render(credCard, h('h2', {text: fill(S.titles.admin.accounts.title.credentials, {user: a.user, exchange: a.exchange, label: a.label})}), rows,
      h('div', {class: 'row'}, Button({label: S.buttons.admin.accounts.btn.addKey, variant: 'secondary', onClick: addKey}), Button({label: S.buttons.common.btn.save, onClick: save}), Button({label: S.buttons.common.btn.cancel, variant: 'secondary', onClick: () => { credId = null; drawCredForm(); }})),
      h('p', {class: 'mut'}, parts(S.notes.admin.accounts.note.credHelp, {k1: h('code', {text: 'api_key'}), k2: h('code', {text: 'api_secret'})})));
  }

  async function removeKey(a, key) {
    if (await askConfirm(fill(S.messages.admin.accounts.confirm.removeKey, {key, exchange: a.exchange, label: a.label}), S.titles.admin.accounts.title.removeCredential) && await act(() => api.accounts.removeCredential(a.id, key), S.messages.common.msg.removed)) load();
  }
  async function testAccount(a, btn) {
    await whileBusy(btn, async () => {
      try { const r = await api.accounts.test(a.id); toast(r.detail, r.ok ? 'good' : 'bad'); } catch (err) { toast(err.message, 'bad'); }
    }, S.messages.admin.accounts.msg.testing);
  }
  async function remove(a) {
    if (!await askConfirm(fill(S.messages.admin.accounts.confirm.delete, {user: a.user, exchange: a.exchange, label: a.label, n: a.credential_keys.length}), S.titles.admin.accounts.title.deleteAccount)) return;
    if (await act(() => api.accounts.remove(a.id), S.messages.admin.accounts.msg.deleted)) { if (credId === a.id) credId = null; load(); }
  }
  async function add() {
    const r = await act(() => api.accounts.add({user_id: user.number, exchange_id: exchange.number, label: label.value, is_demo: demo.value}), S.messages.admin.accounts.msg.added);
    if (r) { label.clear(); demo.value = false; if (r.user_id !== session.activeId) showAll.value = true; credId = r.id; load(); }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.accounts, VocabularyLiterals.CHANGED.exchanges, VocabularyLiterals.CHANGED.users], () => load().catch(() => {}));
    };
  }
}
