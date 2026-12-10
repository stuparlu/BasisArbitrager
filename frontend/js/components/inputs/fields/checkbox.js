import { h } from '../../../core/dom/build.js';
import { Field } from './field.js';

export class CheckboxField extends Field {
  constructor({checked = false, ...rest} = {}) {
    super(rest);
    this.mount(h('input', {type: 'checkbox', checked}), {captionAfter: true});
  }
  get value() { return this.input.checked; }
  set value(v) { this.input.checked = !!v; }
}
