import { h } from '../core/dom.js';
import { S } from '../strings.js';
import { Button } from './button.js';
import { Card } from './card.js';

let closeCurrent = null;

/** Modal dialog replacing the browser's confirm/prompt. Resolves true (ok, no input), the input text, or null (cancel / Escape / backdrop).
 *  A newer dialog cancels an open one. */
export function dialog({title, message = '', input = null, inputType = 'text', okText = S.components.dialog.btn.ok, danger = false}) {
  if (closeCurrent) closeCurrent(null);
  return new Promise(resolve => {
    const prevFocus = document.activeElement;
    const inp = input !== null ? h('input', {class: 'input input--full', type: inputType, value: input, autocomplete: inputType === 'password' ? 'new-password' : null}) : null;
    const cancel = Button({label: S.common.btn.cancel, variant: 'secondary', onClick: () => finish(null)});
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

export const askConfirm = (message, okText = S.components.dialog.btn.confirm, title = S.components.dialog.title.confirm) => dialog({title, message, okText, danger: true}).then(v => v === true);
/** Text typed by the user, or null when cancelled. */
export const askInput = (label, value = '', title = S.components.dialog.title.edit) => dialog({title, message: label, input: value, okText: S.common.btn.save});
/** Secret typed by the user (shown as dots), or null when cancelled. */
export const askPassword = (label, title = S.common.label.password) => dialog({title, message: label, input: '', inputType: 'password', okText: S.components.dialog.btn.setPassword});

/** Read-only detail modal: arbitrary DOM content, a Close button, Escape/backdrop close. Not a promise; returns nothing the caller needs. */
export function openModal({title, content, wide = true}) {
  if (closeCurrent) closeCurrent(null);
  const prevFocus = document.activeElement;
  const close = Button({label: S.common.btn.close, variant: 'secondary', onClick: () => finish()});
  const box = h('div', {class: ['modal', 'modal--dialog', wide && 'modal--wide'], role: 'dialog', 'aria-modal': 'true',
    onMousedown: e => { if (e.target === box) finish(); },
    onKeydown: e => { if (e.key === 'Escape') { e.preventDefault(); finish(); } }},
    Card({}, h('div', {class: 'modal__head'}, h('h1', {text: title}), close), h('div', {class: 'modal__body'}, content)));
  function finish() { box.remove(); closeCurrent = null; if (prevFocus?.focus) prevFocus.focus(); }
  closeCurrent = finish;
  document.body.append(box);
  close.focus();
}
