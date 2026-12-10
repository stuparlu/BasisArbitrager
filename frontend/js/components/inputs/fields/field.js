import { h } from '../../../core/dom/build.js';

const WIDTHS = {num: 'input--num', mid: 'input--mid', sym: 'input--sym', wide: 'input--wide', full: 'input--full'};

/** Base of every form field: a <label> holding a caption and one control (`this.input`).
 *  Options: label (caption), inline (caption beside the control), suffix (text after it), width (num | mid | sym | wide | full). */
export class Field {
  constructor({label = null, inline = false, suffix = null, width = null, class: cls = null} = {}) {
    if (width && !WIDTHS[width]) throw new Error(`unknown field width '${width}'`);
    this.opts = {label, inline, suffix, width, cls};
    this.input = null; this.el = null;
  }

  widthClass() { return this.opts.width ? WIDTHS[this.opts.width] : null; }

  /** Subclasses call this once with their control. `captionAfter` puts the caption after the control (check boxes). */
  mount(control, {captionAfter = false} = {}) {
    const {label, inline, suffix, cls} = this.opts;
    const caption = label ? h('span', {text: label}) : null;
    this.input = control;
    this.el = h('label', {class: ['field', (inline || captionAfter) && 'field--inline', cls]},
      captionAfter ? null : caption, control, captionAfter ? caption : null, suffix ? h('span', {text: suffix}) : null);
    return this;
  }

  get value() { return this.input.value; }
  set value(v) { this.input.value = v; }
  get disabled() { return this.input.disabled; }
  set disabled(b) { this.input.disabled = b; }
  focus() { this.input.focus(); return this; }
  /** Register a change listener (fires when the user commits a value). */
  onChange(fn) { this.input.addEventListener('change', fn); return this; }
}
