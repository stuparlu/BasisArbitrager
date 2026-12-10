import { Card, Note } from '../../../components/primitives/card.js';
import { S } from '../../../common/literals/index.js';
import { PasswordForm } from '../../../components/inputs/password-form.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import { session } from '../../../core/state/session.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';

/** The logged-in user's own login data and password change (everyone, not only administrators). */
export class AccountView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.account, label: S.titles.nav.tabs.admin.login});
  const who = h('div');
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.login}), Card({title: S.titles.admin.account.title.login}, who),
    Card({title: S.titles.admin.account.title.changePassword}, PasswordForm().el, Note(S.notes.admin.account.note.changePassword)));
    this.el = el;
    this.onShow = () => {
      const u = session.user;
      render(who, h('p', {}, S.labels.admin.account.label.userName, h('b', {text: u?.username ?? ''})), h('p', {}, S.labels.admin.account.label.email, h('b', {text: u?.email ?? S.labels.core.format.none})), h('p', {}, S.labels.admin.account.label.role, h('b', {text: u?.is_admin ? S.labels.admin.account.label.roleAdmin : S.labels.admin.account.label.roleUser})));
    };
  }
}
