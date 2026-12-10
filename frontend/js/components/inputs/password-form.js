import { api } from '../../api/index.js';
import { S } from '../../common/literals/index.js';
import { h } from '../../core/dom/build.js';
import { Button, whileBusy } from '../primitives/button.js';
import { PasswordField } from './fields/index.js';
import { Form } from './form.js';
import { toast } from '../feedback/toast.js';

/** Change-own-password form (current + new + repeat). The server checks length (setting auth.password_min_len) and the current password.
 *  onDone() runs after a successful change. Returns {el, focus()}. */
export function PasswordForm({onDone, extra = null, label = S.buttons.components.passwordForm.btn.change} = {}) {
  const current = new PasswordField({label: S.labels.components.passwordForm.label.current, width: 'wide'}), next = new PasswordField({label: S.labels.components.passwordForm.label.new, width: 'wide'}), again = new PasswordField({label: S.labels.components.passwordForm.label.repeat, width: 'wide'});
  const error = h('p', {class: 'neg login__error', hidden: true});
  const btn = Button({label, submit: true});
  for (const f of [current, next, again]) f.input.autocomplete = f === current ? 'current-password' : 'new-password';
  async function submit() {
    const show = m => { error.textContent = m; error.hidden = !m; };
    show('');
    if (!current.value || !next.value) return show(S.messages.components.passwordForm.msg.fillIn);
    if (next.value !== again.value) return show(S.messages.components.passwordForm.msg.mismatch);
    try { await whileBusy(btn, () => api.auth.changePassword(current.value, next.value)); } catch (e) { return show(e.message); }
    current.value = next.value = again.value = ''; toast(S.messages.components.passwordForm.msg.changed, 'good'); onDone?.();
  }
  const el = Form({onSubmit: submit, layout: 'col', class: 'login__form'}, current.el, next.el, again.el, error, h('div', {class: 'modal__actions'}, extra, btn));
  return {el, focus: () => current.focus()};
}
