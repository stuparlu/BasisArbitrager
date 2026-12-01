import { api } from '../../../api/index.js';
import { Badge } from '../../../components/badge.js';
import { Button } from '../../../components/button.js';
import { Card } from '../../../components/card.js';
import { DataTable, actionsColumn } from '../../../components/data-table.js';
import { askConfirm, askInput } from '../../../components/dialog.js';
import { TextField } from '../../../components/fields/index.js';
import { Form } from '../../../components/form.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { chooseUser, refreshUsers, session, setUser } from '../../../core/session.js';

/** Users of the app (who owns watchlists and accounts). */
export function createUsers() {
  const tableHost = h('div'), name = new TextField({label: 'Username', placeholder: 'username'});
  const el = h('section', {}, h('h1', {text: 'Users'}), Card({title: 'Users'}, tableHost),
    Card({title: 'Add user'}, Form({onSubmit: add}, name.el, Button({label: 'Add user', submit: true}))));

  async function load() { await refreshUsers(); draw(); }

  function draw() {
    render(tableHost, DataTable({rows: session.users, empty: 'no users', columns: [
      {label: 'ID', key: 'id'},
      {label: 'Username', align: 'left', render: u => [u.username, u.id === session.activeId ? [' ', Badge('active', 'ok')] : null]},
      {label: 'Accounts', key: 'accounts_count'}, {label: 'Watching', key: 'watchlist_count'},
      {label: 'Created', render: u => new Date(u.created_at).toLocaleDateString()},
      actionsColumn(u => [
        Button({label: 'Rename', variant: 'secondary', size: 'sm', onClick: () => rename(u)}),
        Button({label: 'Delete', variant: 'danger', size: 'sm', onClick: () => remove(u)}),
      ]),
    ]}));
  }

  async function rename(u) {
    const n = await askInput('New username:', u.username, 'Rename user');
    if (n != null && await act(() => api.users.rename(u.id, n), 'Renamed')) { await load(); if (u.id === session.activeId) setUser(u.id); }
  }
  async function remove(u) {
    if (!await askConfirm(`Delete user "${u.username}"?\n\nThis also deletes ${u.accounts_count} account(s) with their credentials and ${u.watchlist_count} watchlist row(s). This cannot be undone.`, 'Delete user')) return;
    if (await act(() => api.users.remove(u.id), `${u.username} deleted`)) { if (u.id === session.activeId) await chooseUser(true); load(); }
  }
  async function add() { if (await act(() => api.users.add(name.value), 'User added')) { name.clear(); load(); } }

  return {id: 'users', label: 'Users', el, show() { load().catch(e => toast(e.message, 'bad')); }, hide() {}};
}
