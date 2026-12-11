import { api } from '../../api/index.js';
import { S, fill } from '../../common/literals/index.js';
import { Button } from '../primitives/button.js';
import { Card } from '../primitives/card.js';
import { DataTable } from '../display/data-table.js';
import { CheckboxField, NumberField, SelectField } from '../inputs/fields/index.js';
import { act, toast } from '../feedback/toast.js';
import { h } from '../../core/dom/build.js';
import { settings } from '../../core/state/settings.js';
import { title as titleCase } from '../../common/format/index.js';
import { IconLiterals } from '../../common/literals/icons/IconLiterals.js';

const fmt = v => typeof v === 'boolean' ? (v ? S.messages.components.settingsCard.msg.on : S.messages.components.settingsCard.msg.off) : String(v);
const range = s => s.type === 'bool' ? S.messages.components.settingsCard.msg.noRange
  : s.type === 'choice' ? s.choices.map(titleCase).join(IconLiterals.SEPARATOR)      // a choice has values, not a range
  : fill(S.messages.components.settingsCard.msg.range, {min: s.min, max: s.max});

/** A card editing a group of settings rows (table `settings`): value, default, allowed range, per-row Reset, one Save that sends only changed values.
 *  Used by Admin > Settings (one collapsible card per group) and Admin > Exchanges (`bare`: the two sections of one exchange's card). `reload()` is called after a save or reset. */
export function SettingsCard({title, rows, reload, saveLabel = fill(S.buttons.components.settingsCard.btn.save, {title: title.toLowerCase()}), intro = null, collapsible = null, bare = false}) {
  const fields = new Map();            // key -> {field, setting}
  const makeField = s => {
    const f = s.type === 'bool' ? new CheckboxField({checked: s.value, label: S.messages.components.settingsCard.msg.on})
      : s.type === 'choice' ? new SelectField({options: s.choices.map(v => ({value: v, label: titleCase(v)})), value: s.value})
      : new NumberField({width: 'num', min: s.min, max: s.max, step: s.type === 'int' ? 1 : 'any', value: s.value});
    fields.set(s.key, {field: f, setting: s}); return f;
  };
  const numeric = s => s.type === 'int' || s.type === 'float';            // the only kinds whose field yields a number
  const current = ({field, setting}) => numeric(setting) ? field.number : field.value;

  async function save() {
    const values = {};
    for (const s of rows) {
      const now = current(fields.get(s.key));
      if (now === null || now === '') { toast(fill(S.messages.components.settingsCard.msg.enterValue, {label: s.label}), 'bad'); return; }
      if (fmt(now) !== fmt(s.value)) values[s.key] = now;
    }
    if (!Object.keys(values).length) { toast(S.messages.components.settingsCard.msg.unchanged); return; }
    if (await act(() => api.settings.patch(values), S.messages.components.settingsCard.msg.saved)) { await settings.load(); reload(); }
  }
  async function reset(s) { if (await act(() => api.settings.reset(s.key), fill(S.messages.components.settingsCard.msg.reset, {label: s.label}))) { await settings.load(); reload(); } }

  const table = DataTable({rows, class: 'settings-table', columns: [
    {label: S.titles.components.settingsCard.col.setting, align: 'left', render: s => [h('div', {text: s.label}), h('div', {class: 'mut', text: s.help})]},
    {label: S.labels.common.label.value, align: 'left', render: s => h('div', {class: 'settings-value'}, makeField(s).el, s.unit ? h('span', {class: 'mut', text: s.unit}) : null)},
    {label: S.titles.components.settingsCard.col.default, align: 'left', render: s => fmt(s.default)},
    {label: S.titles.components.settingsCard.col.allowed, align: 'left', render: s => range(s)},
    {label: '', align: 'left', render: s => Button({label: S.buttons.components.settingsCard.btn.reset, variant: 'secondary', size: 'sm', disabled: s.is_default, onClick: () => reset(s)})}]});
  const save$ = h('div', {class: 'toolbar'}, Button({label: saveLabel, onClick: save}));
  if (bare) return h('div', {class: 'settings-section'}, h('h3', {text: title}), intro, table, save$);          // a section inside another card (Admin > Exchanges): same rows and Save, no card of its own
  return Card({title, collapsible}, intro, table, save$);
}
