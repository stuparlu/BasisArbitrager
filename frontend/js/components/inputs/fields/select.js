import { h } from '../../../core/dom/build.js';
import { S } from '../../../common/literals/index.js';
import { Dropdown } from '../dropdown.js';
import { Field } from './field.js';

/** Labelled Dropdown. Same options as Dropdown plus the Field ones. `.number` is the chosen value as a number (null when none). */
export class SelectField extends Field {
  constructor({options = [], value = null, placeholder = null, ...rest} = {}) {
    super(rest);
    this.dropdown = Dropdown({options, value, placeholder});
    this.mount(this.dropdown.el);
  }
  get number() { return this.input.value === '' ? null : Number(this.input.value); }
  setOptions(options, opts) { this.dropdown.setOptions(options, opts); return this; }
}

/** A set of check boxes (e.g. one per exchange). options: [{value, label}] with number values.
 *  `.value` is the array of checked values; `.setOptions(options, selected)` rebuilds it. */
export class CheckGroup {
  constructor({options = [], selected = [], empty = S.empty.components.select.empty} = {}) {
    this.empty = empty;
    this.el = h('div', {class: 'chips'});
    this.setOptions(options, selected);
  }
  setOptions(options, selected = []) {
    this.boxes = options.map(o => h('input', {type: 'checkbox', value: String(o.value), checked: selected.includes(o.value)}));
    this.el.replaceChildren(...(options.length
      ? options.map((o, i) => h('label', {class: 'field field--inline'}, this.boxes[i], h('span', {text: o.label})))
      : [h('span', {class: 'mut', text: this.empty})]));
    return this;
  }
  get value() { return this.boxes.filter(b => b.checked).map(b => Number(b.value)); }
}
