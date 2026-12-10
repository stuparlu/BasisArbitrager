import { h } from '../../core/dom/build.js';

/** A real <form>: Enter in a field submits. Put Button({submit: true}) inside for the main action.
 *  layout 'row' (default) lays fields out side by side and wraps. */
export function Form({onSubmit, layout = 'row', class: cls} = {}, ...children) {
  return h('form', {class: ['form', layout === 'row' && 'row', cls], noValidate: true,
    onSubmit: e => { e.preventDefault(); onSubmit?.(e); }}, children);
}

/** Loose line of controls (not a <form>): used for repeatable rows such as one market or one credential key. */
export const FormRow = (...children) => h('div', {class: 'form-row'}, children);
