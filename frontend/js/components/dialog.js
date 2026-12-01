import { h } from '../core/dom.js';
import { Button } from './button.js';
import { Card } from './card.js';

let closeCurrent = null;

/** Modal dialog replacing the browser's confirm/prompt. Resolves true (ok, no input), the input text, or null (cancel / Escape / backdrop).
 *  A newer dialog cancels an open one. */
export function dialog({title, message = '', input = null, inputType = 'text', okText = 'OK', danger = false}) {
  if (closeCurrent) closeCurrent(null);
  return new Promise(resolve => {
    const prevFocus = document.activeElement;
    const inp = input !== null ? h('input', {class: 'input input--full', type: inputType, value: input, autocomplete: inputType === 'password' ? 'new-password' : null}) : null;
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
/** Secret typed by the user (shown as dots), or null when cancelled. */
export const askPassword = (label, title = 'Password') => dialog({title, message: label, input: '', inputType: 'password', okText: 'Set password'});
