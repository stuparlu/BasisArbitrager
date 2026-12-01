import { Card, Note } from '../../../components/card.js';
import { PasswordForm } from '../../../components/password-form.js';
import { h, render } from '../../../core/dom.js';
import { session } from '../../../core/session.js';

/** The logged-in user's own login data and password change (everyone, not only administrators). */
export function createAccount() {
  const who = h('div');
  const el = h('section', {}, h('h1', {text: 'My login'}), Card({title: 'Login'}, who),
    Card({title: 'Change password'}, PasswordForm().el, Note('Changing it ends your other sessions. Forgotten passwords are reset by an administrator.')));
  return {
    id: 'login', label: 'My login', el,
    show() {
      const u = session.user;
      render(who, h('p', {}, 'User name: ', h('b', {text: u?.username ?? ''})), h('p', {}, 'E-mail: ', h('b', {text: u?.email ?? '–'})), h('p', {}, 'Role: ', h('b', {text: u?.is_admin ? 'administrator' : 'user'})));
    },
    hide() {},
  };
}
