import { api } from '../../../api/index.js';
import { S, fill } from '../../../strings.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { showTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm, askInput, askPassword } from '../../../components/dialog.js';
import { CheckboxField, PasswordField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { refreshUsers, session } from '../../../core/session.js';

const when = ms => ms ? new Date(ms).toLocaleString() : '–';

/** Users of the app. Only an administrator creates accounts and sets passwords: there is no sign-up and no e-mail verification. */
export class UsersView extends View {
  constructor() {
    super({id: 'users', label: S.nav.tabs.admin.users});
  const tableHost = h('div');
  const name = new TextField({label: S.admin.users.label.username, placeholder: S.admin.users.placeholder.username}), email = new TextField({label: S.admin.users.label.email, placeholder: S.admin.users.placeholder.email, width: 'wide'});
  const password = new PasswordField({label: S.common.label.password, width: 'mid'}), admin = new CheckboxField({label: S.admin.users.label.admin});
  const el = h('section', {}, h('h1', {text: S.nav.tabs.admin.users}), Card({title: S.common.label.users}, tableHost,
      Note(S.admin.users.note.users)),
    Card({title: S.admin.users.title.createUser}, Form({onSubmit: add}, name.el, email.el, password.el, admin.el, Button({label: S.admin.users.btn.createUser, submit: true})),
      Note(S.admin.users.note.createUser)));

  const life = this.life;
  async function load() { await refreshUsers(); draw(); }

  const flag = (u, key) => new CheckboxField({checked: u[key]}).onChange(async ev => { if (!await act(() => api.users.patch(u.id, {[key]: ev.target.checked}))) { ev.target.checked = !ev.target.checked; return; } load(); }).el;

  function draw() {
    showTable(tableHost, {rows: session.users, empty: S.admin.users.empty.users, columns: [
      {label: S.admin.users.col.id, key: 'id'},
      {label: S.admin.users.col.username, align: 'left', render: u => [u.username, u.id === session.activeId ? [' ', Badge(S.admin.users.badge.you, 'ok')] : null]},
      {label: S.admin.users.col.email, align: 'left', render: u => u.email ?? '–'},
      {label: S.admin.users.col.admin, render: u => flag(u, 'is_admin')}, {label: S.admin.users.col.active, render: u => flag(u, 'is_active')},
      {label: S.common.label.password, render: u => !u.has_password ? Badge(S.admin.users.badge.none, 'bad') : u.must_change_password ? Badge(S.admin.users.badge.mustChange) : Badge(S.admin.users.badge.set, 'ok')},
      {label: S.admin.users.col.lastLogin, render: u => when(u.last_login_at)},
      {label: S.common.label.accounts, key: 'accounts_count'}, {label: S.common.label.watching, key: 'watchlist_count'},
      actionsColumn(u => [
        Button({label: S.admin.users.btn.rename, variant: 'secondary', size: 'sm', onClick: () => rename(u)}),
        Button({label: S.admin.users.btn.email, variant: 'secondary', size: 'sm', onClick: () => setEmail(u)}),
        Button({label: S.admin.users.btn.setPassword, variant: 'secondary', size: 'sm', onClick: () => setPassword(u)}),
        Button({label: S.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(u)}),
      ]),
    ]});

  }

  async function rename(u) {
    const n = await askInput(S.admin.users.prompt.newUsername, u.username, S.admin.users.title.renameUser);
    if (n != null && await act(() => api.users.rename(u.id, n), S.admin.users.msg.renamed)) load();
  }
  async function setEmail(u) {
    const e = await askInput(S.admin.users.prompt.email, u.email ?? '', fill(S.admin.users.title.emailOf, {name: u.username}));
    if (e != null && await act(() => api.users.patch(u.id, {email: e.trim() || null}), S.admin.users.msg.emailSaved)) load();
  }
  async function setPassword(u) {
    const p = await askPassword(fill(S.admin.users.prompt.password, {name: u.username}), S.admin.users.title.setPassword);
    if (p != null && await act(() => api.users.setPassword(u.id, p), S.admin.users.msg.passwordSet)) load();
  }
  async function remove(u) {
    if (!await askConfirm(fill(S.admin.users.confirm.delete, {name: u.username, accounts: u.accounts_count, watchlist: u.watchlist_count}), S.admin.users.title.deleteUser)) return;
    if (await act(() => api.users.remove(u.id), fill(S.admin.users.msg.deleted, {name: u.username}))) load();
  }
  async function add() {
    if (!name.text) { toast(S.admin.users.msg.enterUsername, 'bad'); return; }
    if (await act(() => api.users.add({username: name.text, email: email.text || null, password: password.value || null, is_admin: admin.value}), S.admin.users.msg.created)) {
      name.clear(); email.clear(); password.clear(); admin.input.checked = false; load();
    }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed(['users'], () => load().catch(() => {}));
    };
  }
}
