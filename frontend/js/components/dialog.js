import { h } from '../core/dom.js';
import { Button } from './button.js';
import { Card } from './card.js';
import { SelectField } from './fields/index.js';

let closeCurrent = null;

/** Modal dialog replacing the browser's confirm/prompt. Resolves true (ok, no input), the input text, or null (cancel / Escape / backdrop).
 *  A newer dialog cancels an open one. */
export function dialog({title, message = '', input = null, okText = 'OK', danger = false}) {
  if (closeCurrent) closeCurrent(null);
  return new Promise(resolve => {
    const prevFocus = document.activeElement;
    const inp = input !== null ? h('input', {class: 'input input--full', value: input}) : null;
    const cancel = Button({label: 'Cancel', variant: 'secondary', onClick: () => finish(null)});
    const ok = Button({label: okText, variant: danger ? 'danger' : 'primary', onClick: () => finish(input === null ? true : inp.value)});
    const box = h('div', {class: 'modal modal--dialog', role: 'dialog', 'aria-modal': 'true',
      onMousedown: e => { if (e.target === box) finish(null); },          // click on the dark backdrop cancels
      onKeydown: e => {
        if (e.key === 'Escape') { e.preventDefault(); finish(null); }
        else if (e.key === 'Enter' && e.target !== cancel) { e.preventDefault(); ok.click(); }
      }},
      Card({}, h('h1', {text: title}), h('p', {class: 'modal__msg', text: message, hidden: !message}), inp, h('div', {class: 'modal__actions'}, cancel, ok)));
    function finish(v) { box.remove(); closeCurrent = null; if (prevFocus?.focus) prevFocus.focus(); resolve(v); }
    closeCurrent = finish;
    document.body.append(box);
    (inp || cancel).focus(); inp?.select();
  });
}

export const askConfirm = (message, okText = 'Confirm', title = 'Please confirm') => dialog({title, message, okText, danger: true}).then(v => v === true);
/** Text typed by the user, or null when cancelled. */
export const askInput = (label, value = '', title = 'Edit') => dialog({title, message: label, input: value, okText: 'Save'});

/** Modal user chooser. Resolves the chosen user id, or null when cancelled (only if `cancelable`: switching users; the first start must choose).
 *  Escape, a click on the backdrop and Enter work like in the other dialogs. */
export function pickUser(users, {cancelable = false, current = null} = {}) {
  return new Promise(resolve => {
    const field = new SelectField({label: 'User', options: users.map(u => ({value: u.id, label: `${u.username} (id ${u.id})`}))});
    field.value = users.some(u => u.id === current) ? current : users[0].id;          // default: current user, else the first user
    const done = v => { box.remove(); resolve(v); };
    const go = () => done(field.number);
    const cancel = cancelable ? Button({label: 'Cancel', variant: 'secondary', onClick: () => done(null)}) : null;
    const box = h('div', {class: 'modal modal--dialog', role: 'dialog', 'aria-modal': 'true',
      onKeydown: e => { if (cancelable && e.key === 'Escape') done(null); else if (e.key === 'Enter' && e.target !== cancel) { e.preventDefault(); go(); } },
      onMousedown: e => { if (cancelable && e.target === box) done(null); }},
      Card({}, h('h1', {text: cancelable ? 'Switch user' : 'Who is using the app?'}),
        h('p', {class: 'modal__msg', text: cancelable ? 'Everything you see (watchlist, dashboard, history) is shown for the chosen user.' : 'Choose the user to continue as.'}),
        h('div', {class: 'modal__field'}, field.el),
        h('div', {class: 'modal__actions'}, cancel, Button({label: cancelable ? 'Switch' : 'Continue', onClick: go}))));
    document.body.append(box); field.focus();
  });
}
