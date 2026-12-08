import { Card, Note } from '../../../components/card.js';
import { S } from '../../../strings.js';
import { PasswordForm } from '../../../components/password-form.js';
import { h, render } from '../../../core/dom.js';
import { View } from '../../../core/view.js';
import { session } from '../../../core/session.js';

/** The logged-in user's own login data and password change (everyone, not only administrators). */
export class AccountView extends View {
  constructor() {
    super({id: 'login', label: S.nav.tabs.admin.login});
  const who = h('div');
  const el = h('section', {}, h('h1', {text: S.nav.tabs.admin.login}), Card({title: S.admin.account.title.login}, who),
    Card({title: S.admin.account.title.changePassword}, PasswordForm().el, Note(S.admin.account.note.changePassword)));
    this.el = el;
    this.onShow = () => {
      const u = session.user;
      render(who, h('p', {}, S.admin.account.label.userName, h('b', {text: u?.username ?? ''})), h('p', {}, S.admin.account.label.email, h('b', {text: u?.email ?? '–'})), h('p', {}, S.admin.account.label.role, h('b', {text: u?.is_admin ? S.admin.account.label.roleAdmin : S.admin.account.label.roleUser})));
    };
  }
}
