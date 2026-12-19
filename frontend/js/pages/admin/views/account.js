import { api } from '../../../api/index.js';
import { S, fill } from '../../../common/literals/index.js';
import { Button } from '../../../components/primitives/button.js';
import { Card, Note } from '../../../components/primitives/card.js';
import { showTable, actionsColumn } from '../../../components/display/data-table.js';
import { askConfirm } from '../../../components/feedback/dialog.js';
import { SelectField, TextField } from '../../../components/inputs/fields/index.js';
import { Form } from '../../../components/inputs/form.js';
import { act, toast } from '../../../components/feedback/toast.js';
import { PasswordForm } from '../../../components/inputs/password-form.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { session } from '../../../core/state/session.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';
import { title } from '../../../common/format/index.js';

/** The logged-in user's own login data, password change and notification addresses (everyone, not only administrators).
 *  The Notifications card lists the addresses the user added — the digest goes to EACH of them — and lets them add one
 *  (pick an enabled notifier, type the address) or delete one. */
export class AccountView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.account, label: S.titles.nav.tabs.admin.login});
  const who = h('div'), entriesHost = h('div'), formHost = h('div');
  let notifiers = [], entries = [];
  const notifier = new SelectField({label: S.labels.admin.account.label.notifier, placeholder: S.placeholders.common.choose});
  const address = new TextField({label: S.labels.admin.account.label.address, placeholder: S.placeholders.admin.account.placeholder.address, width: 'wide'});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.login}), Card({title: S.titles.admin.account.title.login}, who),
    Card({title: S.titles.admin.account.title.changePassword}, PasswordForm().el, Note(S.notes.admin.account.note.changePassword)),
    Card({title: S.titles.admin.account.title.notifications}, entriesHost, formHost, Note(S.notes.admin.account.note.notifications)));

  const nameOf = id => notifiers.find(n => n.id === id)?.name ?? '';

  async function load() {
    const m = await api.notifiers.mine();
    notifiers = m.notifiers; entries = m.entries;
    drawEntries(); drawForm();
  }

  function drawEntries() {
    showTable(entriesHost, {rows: entries, empty: S.empty.admin.account.empty.entries, columns: [
      {label: S.labels.admin.account.label.notifier, align: 'left', render: e => title(nameOf(e.notifier_id))},
      {label: S.labels.admin.account.label.address, key: 'address', align: 'left'},
      actionsColumn(e => Button({label: S.buttons.common.btn.delete, variant: 'danger', size: 'sm', onClick: () => removeEntry(e)})),
    ]});
  }

  function drawForm() {
    if (!notifiers.length) { render(formHost, h('p', {class: 'mut', text: S.empty.admin.account.empty.notifiers})); return; }
    notifier.setOptions(notifiers.map(n => ({value: n.id, label: title(n.name)})), {keep: false});
    render(formHost, Form({onSubmit: addEntry}, notifier.el, address.el, Button({label: S.buttons.admin.account.btn.addAddress, submit: true})));
  }

  async function addEntry() {
    if (!address.text || notifier.number == null) { toast(S.messages.admin.account.msg.needAddress, 'bad'); return; }
    if (await act(() => api.notifiers.addEntry(notifier.number, address.text), S.messages.admin.account.msg.entryAdded)) { address.clear(); load().catch(e => toast(e.message, 'bad')); }
  }

  async function removeEntry(e) {
    if (!await askConfirm(fill(S.messages.admin.account.confirm.deleteEntry, {address: e.address}), S.buttons.common.btn.delete, S.titles.admin.account.title.deleteEntry)) return;
    if (await act(() => api.notifiers.removeEntry(e.id), S.messages.admin.account.msg.entryDeleted)) load().catch(err => toast(err.message, 'bad'));
  }

    this.el = el;
    this.onShow = async () => {
      const u = session.user;
      render(who, h('p', {}, S.labels.admin.account.label.userName, h('b', {text: u?.username ?? ''})), h('p', {}, S.labels.admin.account.label.email, h('b', {text: u?.email ?? S.labels.core.format.none})), h('p', {}, S.labels.admin.account.label.role, h('b', {text: u?.is_admin ? S.labels.admin.account.label.roleAdmin : S.labels.admin.account.label.roleUser})));
      try { await load(); } catch (e) { toast(e.message, 'bad'); }
    };
  }
}
