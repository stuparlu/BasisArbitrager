import { api } from '../api/index.js';
import { Button, whileBusy } from '../components/button.js';
import { Card, Note } from '../components/card.js';
import { TextField } from '../components/fields/index.js';
import { Form } from '../components/form.js';
import { PasswordForm } from '../components/password-form.js';
import { h } from '../core/dom.js';

/** Full-page login. There is no sign-up and no "forgot password": accounts and password resets come from an administrator.
 *  Resolves with the logged-in user (as the server reports it). */
export function showLogin(root = document.body) {
  return new Promise(resolve => {
    const login = new TextField({label: 'User name or e-mail', width: 'wide', autocomplete: 'username'});
    const password = new TextField({label: 'Password', width: 'wide', type: 'password', autocomplete: 'current-password'});
    const error = h('p', {class: 'neg login__error', hidden: true});
    const btn = Button({label: 'Log in', submit: true});
    async function submit() {
      error.hidden = true;
      if (!login.text || !password.value) { error.textContent = 'Enter your user name (or e-mail) and password.'; error.hidden = false; return; }
      try {
        const user = await whileBusy(btn, () => api.auth.login(login.text, password.value));
        box.remove(); resolve(user);
      } catch (e) { password.value = ''; error.textContent = e.message; error.hidden = false; password.focus(); }
    }
    const box = h('div', {class: 'login'}, Card({title: 'BasisArbitrager'}, Form({onSubmit: submit, layout: 'col', class: 'login__form'}, login.el, password.el, error, btn),
      Note('Ask an administrator for an account.')));
    root.append(box); login.focus();
  });
}

/** Modal that cannot be dismissed: an account whose password was set by an administrator must choose its own before anything else.
 *  Resolves with the refreshed user. */
export function forcePasswordChange(root = document.body) {
  return new Promise(resolve => {
    const out = Button({label: 'Log out', variant: 'secondary', onClick: async () => { await api.auth.logout().catch(() => {}); location.reload(); }});
    const form = PasswordForm({extra: out, onDone: async () => { const me = await api.auth.me(); box.remove(); resolve(me); }});
    const box = h('div', {class: 'modal modal--dialog', role: 'dialog', 'aria-modal': 'true'},
      Card({}, h('h1', {text: 'Choose your own password'}), h('p', {class: 'modal__msg', text: 'An administrator set your current password. Choose a new one to continue.'}), form.el));
    root.append(box); form.focus();
  });
}
