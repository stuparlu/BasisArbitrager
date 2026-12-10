import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Badge } from '../../../components/primitives/badge.js';
import { Button } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm, askInput, askPassword } from '../../../components/feedback/dialog.js';
import { CheckboxField, PasswordField, TextField } from '../../../components/inputs/fields/index.js';
import { Form } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { session } from '../../../core/state/session.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import {VocabularyLiterals} from '../../../common/literals/vocabulary/VocabularyLiterals.js';

const when = ms => ms ? new Date(ms).toLocaleString() : S.labels.core.format.none;

/** Users of the app. Only an administrator creates accounts and sets passwords: there is no sign-up and no e-mail verification. */
export class UsersView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.users, label: S.titles.nav.tabs.admin.users});
  const tableHost = h('div');
  const name = new TextField({label: S.labels.admin.users.label.username, placeholder: S.placeholders.admin.users.placeholder.username}), email = new TextField({label: S.labels.admin.users.label.email, placeholder: S.placeholders.admin.users.placeholder.email, width: 'wide'});
  const password = new PasswordField({label: S.labels.common.label.password, width: 'mid'}), admin = new CheckboxField({label: S.labels.admin.users.label.admin});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.users}), Card({title: S.labels.common.label.users}, tableHost,
      Note(S.notes.admin.users.note.users)),
    Card({title: S.titles.admin.users.title.createUser}, Form({onSubmit: add}, name.el, email.el, password.el, admin.el, Button({label: S.buttons.admin.users.btn.createUser, submit: true})),
      Note(S.notes.admin.users.note.createUser)));

  const life = this.life;
  async function load() { await session.refreshUsers(); draw(); }

  const flag = (u, key) => new CheckboxField({checked: u[key]}).onChange(async ev => { if (!await act(() => api.users.patch(u.id, {[key]: ev.target.checked}))) { ev.target.checked = !ev.target.checked; return; } load(); }).el;

  function draw() {
    showTable(tableHost, {rows: session.users, empty: S.empty.admin.users.empty.users, columns: [
      {label: S.titles.admin.users.col.id, key: 'id'},
      {label: S.titles.admin.users.col.username, align: 'left', render: u => [u.username, u.id === session.activeId ? [' ', Badge(S.badges.admin.users.badge.you, 'ok')] : null]},
      {label: S.titles.admin.users.col.email, align: 'left', render: u => u.email ?? S.labels.core.format.none},
      {label: S.titles.admin.users.col.admin, render: u => flag(u, 'is_admin')}, {label: S.titles.admin.users.col.active, render: u => flag(u, 'is_active')},
      {label: S.labels.common.label.password, render: u => !u.has_password ? Badge(S.badges.admin.users.badge.none, 'bad') : u.must_change_password ? Badge(S.badges.admin.users.badge.mustChange) : Badge(S.badges.admin.users.badge.set, 'ok')},
      {label: S.titles.admin.users.col.lastLogin, render: u => when(u.last_login_at)},
      {label: S.labels.common.label.accounts, key: 'accounts_count'}, {label: S.labels.common.label.watching, key: 'watchlist_count'},
      actionsColumn(u => [
        Button({label: S.buttons.admin.users.btn.rename, variant: 'secondary', size: 'sm', onClick: () => rename(u)}),
        Button({label: S.buttons.admin.users.btn.email, variant: 'secondary', size: 'sm', onClick: () => setEmail(u)}),
        Button({label: S.buttons.admin.users.btn.setPassword, variant: 'secondary', size: 'sm', onClick: () => setPassword(u)}),
        Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => remove(u)}),
      ]),
    ]});

  }

  async function rename(u) {
    const n = await askInput(S.messages.admin.users.prompt.newUsername, u.username, S.titles.admin.users.title.renameUser);
    if (n != null && await act(() => api.users.rename(u.id, n), S.messages.admin.users.msg.renamed)) load();
  }
  async function setEmail(u) {
    const e = await askInput(S.messages.admin.users.prompt.email, u.email ?? '', fill(S.titles.admin.users.title.emailOf, {name: u.username}));
    if (e != null && await act(() => api.users.patch(u.id, {email: e.trim() || null}), S.messages.admin.users.msg.emailSaved)) load();
  }
  async function setPassword(u) {
    const p = await askPassword(fill(S.messages.admin.users.prompt.password, {name: u.username}), S.titles.admin.users.title.setPassword);
    if (p != null && await act(() => api.users.setPassword(u.id, p), S.messages.admin.users.msg.passwordSet)) load();
  }
  async function remove(u) {
    if (!await askConfirm(fill(S.messages.admin.users.confirm.delete, {name: u.username, accounts: u.accounts_count, watchlist: u.watchlist_count}), S.titles.admin.users.title.deleteUser)) return;
    if (await act(() => api.users.remove(u.id), fill(S.messages.admin.users.msg.deleted, {name: u.username}))) load();
  }
  async function add() {
    if (!name.text) { toast(S.messages.admin.users.msg.enterUsername, 'bad'); return; }
    if (await act(() => api.users.add({username: name.text, email: email.text || null, password: password.value || null, is_admin: admin.value}), S.messages.admin.users.msg.created)) {
      name.clear(); email.clear(); password.clear(); admin.input.checked = false; load();
    }
  }

    this.el = el;
    this.onShow = () => {
      load().catch(e => toast(e.message, 'bad'));
      life.changed([VocabularyLiterals.CHANGED.users], () => load().catch(() => {}));
    };
  }
}
