import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm, askInput, askPassword } from '../../../components/dialog.js';
import { CheckboxField, PasswordField, TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { lifecycle } from '../../../core/lifecycle.js';
import { refreshUsers, session } from '../../../core/session.js';

const when = ms => ms ? new Date(ms).toLocaleString() : '–';

/** Users of the app. Only an administrator creates accounts and sets passwords: there is no sign-up and no e-mail verification. */
export function createUsers() {
  const tableHost = h('div');
  const name = new TextField({label: 'Username', placeholder: 'username'}), email = new TextField({label: 'E-mail (optional)', placeholder: 'name@example.com', width: 'wide'});
  const password = new PasswordField({label: 'Password', width: 'mid'}), admin = new CheckboxField({label: 'administrator'});
  const el = h('section', {}, h('h1', {text: 'Users'}), Card({title: 'Users'}, tableHost,
      Note('Users log in with their username or e-mail and a password. A password you set here must be changed by the user at the next login. Setting a password, deactivating or deleting a user ends their sessions. The last active administrator cannot be removed.')),
    Card({title: 'Create user'}, Form({onSubmit: add}, name.el, email.el, password.el, admin.el, Button({label: 'Create user', submit: true})),
      Note('The password needs the minimum length set in Admin > Settings (Authentication).')));

  const life = lifecycle();
  async function load() { await refreshUsers(); draw(); }

  const flag = (u, key) => new CheckboxField({checked: u[key]}).onChange(async ev => { if (!await act(() => api.users.patch(u.id, {[key]: ev.target.checked}))) { ev.target.checked = !ev.target.checked; return; } load(); }).el;

  function draw() {
    render(tableHost, DataTable({rows: session.users, empty: 'no users', columns: [
      {label: 'ID', key: 'id'},
      {label: 'Username', align: 'left', render: u => [u.username, u.id === session.activeId ? [' ', Badge('you', 'ok')] : null]},
      {label: 'E-mail', align: 'left', render: u => u.email ?? '–'},
      {label: 'Admin', render: u => flag(u, 'is_admin')}, {label: 'Active', render: u => flag(u, 'is_active')},
      {label: 'Password', render: u => !u.has_password ? Badge('none', 'bad') : u.must_change_password ? Badge('must change') : Badge('set', 'ok')},
      {label: 'Last login', render: u => when(u.last_login_at)},
      {label: 'Accounts', key: 'accounts_count'}, {label: 'Watching', key: 'watchlist_count'},
      actionsColumn(u => [
        Button({label: 'Rename', variant: 'secondary', size: 'sm', onClick: () => rename(u)}),
        Button({label: 'E-mail', variant: 'secondary', size: 'sm', onClick: () => setEmail(u)}),
        Button({label: 'Set password', variant: 'secondary', size: 'sm', onClick: () => setPassword(u)}),
        Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(u)}),
      ]),
    ]}));
  }

  async function rename(u) {
    const n = await askInput('New username:', u.username, 'Rename user');
    if (n != null && await act(() => api.users.rename(u.id, n), 'Renamed')) load();
  }
  async function setEmail(u) {
    const e = await askInput('E-mail (empty removes it):', u.email ?? '', 'E-mail of ' + u.username);
    if (e != null && await act(() => api.users.patch(u.id, {email: e.trim() || null}), 'E-mail saved')) load();
  }
  async function setPassword(u) {
    const p = await askPassword(`New password for "${u.username}". They must change it at the next login and every session of theirs ends.`, 'Set password');
    if (p != null && await act(() => api.users.setPassword(u.id, p), 'Password set')) load();
  }
  async function remove(u) {
    if (!await askConfirm(`Delete user "${u.username}"?\n\nThis also deletes ${u.accounts_count} account(s) with their credentials, ${u.watchlist_count} watchlist row(s), their reports and their login sessions. This cannot be undone.`, 'Delete user')) return;
    if (await act(() => api.users.remove(u.id), `${u.username} deleted`)) load();
  }
  async function add() {
    if (!name.text) { toast('Enter a username', 'bad'); return; }
    if (await act(() => api.users.add({username: name.text, email: email.text || null, password: password.value || null, is_admin: admin.value}), 'User created')) {
      name.clear(); email.clear(); password.clear(); admin.input.checked = false; load();
    }
  }

  return {id: 'users', label: 'Users', el, show() { life.stop(); load().catch(e => toast(e.message, 'bad')); life.changed(['users'], () => load().catch(() => {})); }, hide() { life.stop(); }};
}
