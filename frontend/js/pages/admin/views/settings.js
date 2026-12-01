import { api } from '../../../api/index.js';
import { Button } from '../../../components/button.js';
import { Card, Note } from '../../../components/card.js';
import { DataTable } from '../../../components/data-table.js';
import { CheckboxField, NumberField, TextField } from '../../../components/fields/index.js';
import { act, toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';
import { loadSettings } from '../../../core/settings.js';

const fmt = v => Array.isArray(v) ? v.join(',') : typeof v === 'boolean' ? (v ? 'on' : 'off') : String(v);
const TEXT = new Set(['list', 'assets']);
const range = s => s.type === 'list' ? `each ≤ ${s.max}` : s.type === 'bool' || s.type === 'assets' ? '–' : `${s.min} – ${s.max}`;

/** Admin > Settings: every tweakable value (table `settings`), grouped. Only changed values are sent; Reset returns a value to its default. */
export function createSettings() {
  const host = h('div');
  const el = h('section', {}, h('h1', {text: 'Settings'}),
    Note('Values are stored in the database. Changes apply immediately: the backend reads them on every use and the frontend reloads them on every navigation (a running view picks up a new polling period at its next tick).'), host);
  let fields = new Map();            // key -> {field, setting}

  function makeField(s) {
    const f = s.type === 'bool' ? new CheckboxField({checked: s.value, label: 'on'})
      : TEXT.has(s.type) ? new TextField({width: s.type === 'assets' ? 'full' : 'wide', value: fmt(s.value)})
      : new NumberField({width: 'num', min: s.min, max: s.max, step: s.type === 'int' ? 1 : 'any', value: s.value});
    fields.set(s.key, {field: f, setting: s}); return f;
  }
  const current = ({field, setting}) => setting.type === 'bool' ? field.value : TEXT.has(setting.type) ? field.value.trim() : field.number;

  function groupCard(name, rows) {
    const table = DataTable({rows, class: 'settings-table', columns: [
      {label: 'Setting', align: 'left', render: s => [h('div', {text: s.label}), h('div', {class: 'mut', text: s.help})]},
      {label: 'Value', align: 'left', render: s => h('div', {class: ['settings-value', TEXT.has(s.type) && 'settings-value--text']}, makeField(s).el, s.unit ? h('span', {class: 'mut', text: s.unit}) : null)},
      {label: 'Default', align: 'left', render: s => TEXT.has(s.type) ? h('span', {class: 'ellipsis', title: fmt(s.default), text: fmt(s.default)}) : fmt(s.default)},
      {label: 'Allowed', align: 'left', render: s => range(s)},
      {label: '', align: 'left', render: s => Button({label: 'Reset', variant: 'secondary', size: 'sm', disabled: s.is_default, onClick: () => reset(s)})}]});
    return Card({title: name}, h('div', {class: 'table-wrap'}, table), h('div', {class: 'toolbar'}, Button({label: `Save ${name.toLowerCase()}`, onClick: () => save(rows)})));
  }

  async function save(rows) {
    const values = {};
    for (const s of rows) {
      const now = current(fields.get(s.key));
      if (now === null || now === '') { toast(`${s.label}: enter a value`, 'bad'); return; }
      if (fmt(now) !== fmt(s.value)) values[s.key] = now;
    }
    if (!Object.keys(values).length) { toast('Nothing changed'); return; }
    if (await act(() => api.settings.patch(values), 'Settings saved')) { await loadSettings(); load(); }
  }
  async function reset(s) { if (await act(() => api.settings.reset(s.key), `${s.label} reset`)) { await loadSettings(); load(); } }

  async function load() {
    const all = await api.settings.list(), groups = new Map();
    all.forEach(s => groups.set(s.group, [...(groups.get(s.group) ?? []), s]));
    fields = new Map();
    render(host, [...groups].map(([name, rows]) => groupCard(name, rows)));
  }

  return {
    id: 'settings', label: 'Settings', el,
    show() { load().catch(e => toast(e.message, 'bad')); },
    hide() {},
  };
}
