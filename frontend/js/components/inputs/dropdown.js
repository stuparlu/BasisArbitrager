import { h } from '../../core/dom/build.js';

/** Drop-down list. options: [{value, label}] (values compared as strings). placeholder adds a first, empty-valued option.
 *  Returns {el, value (get/set), setOptions(options, {keep}), onChange(fn)}. */
export function Dropdown({options = [], value = null, placeholder = null, width = null} = {}) {
  const el = h('select', {class: ['input', width && `input--${width}`]});
  const api = {
    el,
    get value() { return el.value; },
    set value(v) { el.value = String(v ?? ''); },
    /** Replace the options; with keep (default) the current choice survives when it is still offered. */
    setOptions(opts, {keep = true} = {}) {
      const cur = el.value;
      el.replaceChildren();
      if (placeholder != null) el.append(h('option', {value: '', text: placeholder}));
      for (const o of opts) el.append(h('option', {value: String(o.value), text: o.label}));
      if (keep && opts.some(o => String(o.value) === cur)) el.value = cur;
      else if (placeholder == null && opts.length) el.value = String(opts[0].value);
      return api;
    },
    onChange(fn) { el.addEventListener('change', fn); return api; },
    get disabled() { return el.disabled; },
    set disabled(b) { el.disabled = b; },
  };
  api.setOptions(options, {keep: false});
  if (value != null) api.value = value;
  return api;
}
