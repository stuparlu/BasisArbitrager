import { api } from '../../api/index.js';
import { S } from '../../common/literals/index.js';
import { Button, whileBusy } from '../../components/primitives/button.js';
import { Card, Note } from '../../components/primitives/card.js';
import { TextField } from '../../components/inputs/fields/index.js';
import { Form } from '../../components/inputs/form.js';
import { PasswordForm } from '../../components/inputs/password-form.js';
import { h } from '../../core/dom/build.js';

/** Full-page login. There is no sign-up and no "forgot password": accounts and password resets come from an administrator.
 *  Resolves with the logged-in user (as the server reports it). */
export function showLogin(root = document.body) {
  return new Promise(resolve => {
    const login = new TextField({label: S.labels.login.label.login, width: 'wide', autocomplete: 'username'});
    const password = new TextField({label: S.labels.common.label.password, width: 'wide', type: 'password', autocomplete: 'current-password'});
    const error = h('p', {class: 'neg login__error', hidden: true});
    const btn = Button({label: S.buttons.login.btn.login, submit: true});
    async function submit() {
      error.hidden = true;
      if (!login.text || !password.value) { error.textContent = S.messages.login.msg.enterCredentials; error.hidden = false; return; }
      try {
        const user = await whileBusy(btn, () => api.auth.login(login.text, password.value));
        box.remove(); resolve(user);
      } catch (e) { password.value = ''; error.textContent = e.message; error.hidden = false; password.focus(); }
    }
    const box = h('div', {class: 'login'}, Card({title: S.titles.nav.brand}, Form({onSubmit: submit, layout: 'col', class: 'login__form'}, login.el, password.el, error, btn),
      Note(S.notes.login.note.askAdmin)));
    root.append(box); login.focus();
  });
}

/** Modal that cannot be dismissed: an account whose password was set by an administrator must choose its own before anything else.
 *  Resolves with the refreshed user. */
export function forcePasswordChange(root = document.body) {
  return new Promise(resolve => {
    const out = Button({label: S.buttons.app.btn.logout, variant: 'secondary', onClick: async () => { await api.auth.logout().catch(() => {}); location.reload(); }});
    const form = PasswordForm({extra: out, onDone: async () => { const me = await api.auth.me(); box.remove(); resolve(me); }});
    const box = h('div', {class: 'modal modal--dialog', role: 'dialog', 'aria-modal': 'true'},
      Card({}, h('h1', {text: S.titles.login.title.forcePassword}), h('p', {class: 'modal__msg', text: S.messages.login.msg.forcePassword}), form.el));
    root.append(box); form.focus();
  });
}
