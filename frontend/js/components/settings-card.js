import { api } from '../api/index.js';
import { Button } from './button.js';
import { Card } from './card.js';
import { DataTable } from './data-table.js';
import { CheckboxField, NumberField, TextField } from './fields/index.js';
import { act, toast } from './toast.js';
import { h } from '../core/dom.js';
import { loadSettings } from '../core/settings.js';

const fmt = v => Array.isArray(v) ? v.join(',') : typeof v === 'boolean' ? (v ? 'on' : 'off') : String(v);
const TEXT = new Set(['list', 'assets']);
const range = s => s.type === 'list' ? `each ≤ ${s.max}` : s.type === 'bool' || s.type === 'assets' ? '–' : `${s.min} – ${s.max}`;

/** A card editing a group of settings rows (table `settings`): value, default, allowed range, per-row Reset, one Save that sends only changed values.
 *  Used by Admin > Settings (one collapsible card per group) and Admin > Exchanges (`bare`: the two sections of one exchange's card). `reload()` is called after a save or reset. */
export function SettingsCard({title, rows, reload, saveLabel = `Save ${title.toLowerCase()}`, intro = null, collapsible = null, bare = false}) {
  const fields = new Map();            // key -> {field, setting}
  const makeField = s => {
    const f = s.type === 'bool' ? new CheckboxField({checked: s.value, label: 'on'})
      : TEXT.has(s.type) ? new TextField({width: s.type === 'assets' ? 'full' : 'wide', value: fmt(s.value)})
      : new NumberField({width: 'num', min: s.min, max: s.max, step: s.type === 'int' ? 1 : 'any', value: s.value});
    fields.set(s.key, {field: f, setting: s}); return f;
  };
  const current = ({field, setting}) => setting.type === 'bool' ? field.value : TEXT.has(setting.type) ? field.value.trim() : field.number;

  async function save() {
    const values = {};
    for (const s of rows) {
      const now = current(fields.get(s.key));
      if (now === null || now === '') { toast(`${s.label}: enter a value`, 'bad'); return; }
      if (fmt(now) !== fmt(s.value)) values[s.key] = now;
    }
    if (!Object.keys(values).length) { toast('Nothing changed'); return; }
    if (await act(() => api.settings.patch(values), 'Settings saved')) { await loadSettings(); reload(); }
  }
  async function reset(s) { if (await act(() => api.settings.reset(s.key), `${s.label} reset`)) { await loadSettings(); reload(); } }

  const table = DataTable({rows, class: 'settings-table', columns: [
    {label: 'Setting', align: 'left', render: s => [h('div', {text: s.label}), h('div', {class: 'mut', text: s.help})]},
    {label: 'Value', align: 'left', render: s => h('div', {class: ['settings-value', TEXT.has(s.type) && 'settings-value--text']}, makeField(s).el, s.unit ? h('span', {class: 'mut', text: s.unit}) : null)},
    {label: 'Default', align: 'left', render: s => TEXT.has(s.type) ? h('span', {class: 'ellipsis', title: fmt(s.default), text: fmt(s.default)}) : fmt(s.default)},
    {label: 'Allowed', align: 'left', render: s => range(s)},
    {label: '', align: 'left', render: s => Button({label: 'Reset', variant: 'secondary', size: 'sm', disabled: s.is_default, onClick: () => reset(s)})}]});
  const save$ = h('div', {class: 'toolbar'}, Button({label: saveLabel, onClick: save}));
  if (bare) return h('div', {class: 'settings-section'}, h('h3', {text: title}), intro, table, save$);          // a section inside another card (Admin > Exchanges): same rows and Save, no card of its own
  return Card({title, collapsible}, intro, table, save$);
}
