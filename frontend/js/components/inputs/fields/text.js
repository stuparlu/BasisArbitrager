import { h } from '../../../core/dom/build.js';
import { Field } from './field.js';

export class TextField extends Field {
  constructor({value = '', placeholder = null, type = 'text', autocomplete = null, ...rest} = {}) {
    super(rest);
    this.mount(h('input', {type, class: ['input', this.widthClass()], value, placeholder, autocomplete}));
  }
  /** Trimmed text. */
  get text() { return this.input.value.trim(); }
  clear() { this.input.value = ''; return this; }
}

/** Value is never shown and the browser is told not to fill it. */
export class PasswordField extends TextField {
  constructor(opts = {}) { super({...opts, type: 'password', autocomplete: 'new-password'}); }
}

export class NumberField extends Field {
  constructor({value = '', min = null, max = null, step = null, placeholder = null, ...rest} = {}) {
    super({width: 'num', ...rest});
    this.mount(h('input', {type: 'number', class: ['input', this.widthClass()], min, max, step, value, placeholder}));
  }
  /** The number, or null when the box is empty. */
  get number() { return this.input.value === '' ? null : Number(this.input.value); }
}
