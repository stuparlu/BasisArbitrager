import { api } from '../../../api/index.js';
import { Badge, Chips } from '../../../components/badge.js';
import { Button, CloseButton, whileBusy } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm } from '../../../components/dialog.js';
import { CheckboxField, PasswordField, SelectField, TextField } from '../../../components/fields/index.js';
import { Form, FormRow } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { refreshUsers, session } from '../../../core/session.js';

/** One key/value line of the credentials form. The value box is a password field and is never prefilled. */
function credentialRow() {
  const key = new TextField({label: 'Key name', placeholder: 'api_key', width: 'mid'}), value = new PasswordField({label: 'Value', width: 'mid'});
  const el = FormRow(key.el, value.el, CloseButton(() => el.remove()));
  return {el, key, value};
}

/** Accounts on exchanges and the NAMES of their stored credentials (values are never returned by the API). */
export function createAccounts() {
  let accounts = [], users = [], exchanges = [], credId = null, credRows = [];
  const scope = h('span', {class: 'mut'}), tableHost = h('div'), credCard = Card({hidden: true});
  const showAll = new CheckboxField({label: 'show accounts of all users', class: 'admin-only'}).onChange(() => load());
  const user = new SelectField({label: 'User'}), exchange = new SelectField({label: 'Exchange'});
  const label = new TextField({label: 'Label', placeholder: 'demo'}), demo = new CheckboxField({label: 'demo account'});
  const el = h('section', {}, h('h1', {text: 'Accounts & credentials'}),
    Card({title: 'Accounts', meta: scope}, h('div', {class: 'row'}, showAll.el), tableHost,
      Note('Credentials are stored as key/value rows in the database (plain text, as designed). This page only shows the key names, never the values.')),
    credCard,
    Card({title: 'Add account'}, Form({onSubmit: add}, user.el, exchange.el, label.el, demo.el, Button({label: 'Add account', submit: true}))));

  const life = lifecycle();
  async function load() {
    const all = showAll.value;
    [accounts, users, exchanges] = await Promise.all([api.accounts.list(all || session.activeId == null ? null : session.activeId), refreshUsers(), api.exchanges.list()]);
    scope.textContent = all ? '(all users)' : session.user ? `(user ${session.user.username})` : '';
    drawTable();
    user.setOptions(users.map(u => ({value: u.id, label: u.username})), {keep: false}); if (session.activeId != null) user.value = session.activeId;
    exchange.setOptions(exchanges.map(e => ({value: e.id, label: e.name})));
    drawCredForm();
  }

  function drawTable() {
    render(tableHost, DataTable({rows: accounts, empty: 'no accounts for this selection', columns: [
      {label: 'ID', key: 'id'}, {label: 'User', key: 'user', align: 'left'}, {label: 'Exchange', key: 'exchange', align: 'left'}, {label: 'Label', key: 'label', align: 'left'},
      {label: 'Mode', render: a => Badge(a.is_demo ? 'demo' : 'live')},
      {label: 'Stored credential keys', align: 'left', render: a => a.credential_keys.length
        ? Chips(a.credential_keys.map(k => Badge([k + ' ', Button({label: '✕', variant: 'link', size: 'sm', title: 'remove this key', onClick: () => removeKey(a, k)})], 'ok')))
        : Chips(Badge('none', 'bad'))},
      {label: 'Enabled', render: a => new CheckboxField({checked: a.enabled}).onChange(async ev => { await act(() => api.accounts.patch(a.id, {enabled: ev.target.checked})); load(); }).el},
      actionsColumn(a => {
        const test = Button({label: 'Test', variant: 'secondary', size: 'sm', disabled: !a.credential_keys.length, onClick: () => testAccount(a, test)});
        return [Button({label: 'Set credentials', size: 'sm', onClick: () => { credId = a.id; drawCredForm(); credCard.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }}),
                test, Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(a)})];
      }),
    ]}));
  }

  function drawCredForm() {
    const a = accounts.find(x => x.id === credId);
    credCard.hidden = !a; if (!a) { render(credCard); return; }
    const rows = h('div'); credRows = [];
    const addKey = () => { const r = credentialRow(); credRows.push(r); rows.append(r.el); };
    const save = async () => {
      const live = credRows.filter(r => r.el.isConnected);
      if (!live.length) { toast('Click "+ key" to add a credential first', 'bad'); return; }
      const creds = {}; live.forEach(r => { const k = r.key.text, v = r.value.value; if (k && v) creds[k] = v; });
      if (await act(() => api.accounts.setCredentials(a.id, creds), 'Credentials saved')) { credId = null; load(); }
    };
    render(credCard, h('h2', {text: `Credentials — ${a.user} / ${a.exchange} / ${a.label}`}), rows,
      h('div', {class: 'row'}, Button({label: '+ key', variant: 'secondary', onClick: addKey}), Button({label: 'Save', onClick: save}), Button({label: 'Cancel', variant: 'secondary', onClick: () => { credId = null; drawCredForm(); }})),
      h('p', {class: 'mut'}, 'Saving a key that already exists replaces its value; other keys are kept. Values are stored as plain text and never shown again. Click "+ key" to add each credential (Bybit needs ', h('code', {text: 'api_key'}), ' and ', h('code', {text: 'api_secret'}), ').'));
  }

  async function removeKey(a, key) {
    if (await askConfirm(`Remove credential "${key}" from ${a.exchange}/${a.label}?`, 'Remove credential') && await act(() => api.accounts.removeCredential(a.id, key), 'Removed')) load();
  }
  async function testAccount(a, btn) {
    await whileBusy(btn, async () => {
      try { const r = await api.accounts.test(a.id); toast(r.detail, r.ok ? 'good' : 'bad'); } catch (err) { toast(err.message, 'bad'); }
    }, 'Testing…');
  }
  async function remove(a) {
    if (!await askConfirm(`Delete account ${a.user} / ${a.exchange} / ${a.label}?\n\nIts ${a.credential_keys.length} stored credential(s) are deleted too.`, 'Delete account')) return;
    if (await act(() => api.accounts.remove(a.id), 'Account deleted')) { if (credId === a.id) credId = null; load(); }
  }
  async function add() {
    const r = await act(() => api.accounts.add({user_id: user.number, exchange_id: exchange.number, label: label.value, is_demo: demo.value}), 'Account added');
    if (r) { label.clear(); demo.value = false; if (r.user_id !== session.activeId) showAll.value = true; credId = r.id; load(); }
  }

  return {id: 'accounts', label: 'Accounts & credentials', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['accounts', 'exchanges', 'users'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
