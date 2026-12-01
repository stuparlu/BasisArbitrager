import { api } from '../api/index.js';
import { h } from '../core/dom.js';
import { Button, whileBusy } from './button.js';
import { PasswordField } from './fields/index.js';
import { Form } from './form.js';
import { toast } from './toast.js';

/** Change-own-password form (current + new + repeat). The server checks length (setting auth.password_min_len) and the current password.
 *  onDone() runs after a successful change. Returns {el, focus()}. */
export function PasswordForm({onDone, extra = null, label = 'Change password'} = {}) {
  const current = new PasswordField({label: 'Current password', width: 'wide'}), next = new PasswordField({label: 'New password', width: 'wide'}), again = new PasswordField({label: 'Repeat new password', width: 'wide'});
  const error = h('p', {class: 'neg login__error', hidden: true});
  const btn = Button({label, submit: true});
  for (const f of [current, next, again]) f.input.autocomplete = f === current ? 'current-password' : 'new-password';
  async function submit() {
    const show = m => { error.textContent = m; error.hidden = !m; };
    show('');
    if (!current.value || !next.value) return show('Fill in the current and the new password.');
    if (next.value !== again.value) return show('The new passwords are not the same.');
    try { await whileBusy(btn, () => api.auth.changePassword(current.value, next.value)); } catch (e) { return show(e.message); }
    current.value = next.value = again.value = ''; toast('Password changed', 'good'); onDone?.();
  }
  const el = Form({onSubmit: submit, layout: 'col', class: 'login__form'}, current.el, next.el, again.el, error, h('div', {class: 'modal__actions'}, extra, btn));
  return {el, focus: () => current.focus()};
}
