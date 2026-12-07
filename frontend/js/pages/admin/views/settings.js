import { api } from '../../../api/index.js';
import { Note } from '../../../components/card.js';
import { SettingsCard } from '../../../components/settings-card.js';
import { toast } from '../../../components/toast.js';
import { h, render } from '../../../core/dom.js';

const EXCHANGE_KEY = /^(feed|sched|dex)\.[a-z0-9_]+\./;      // feed.<exchange>.<limit>, sched.<exchange>.<limit> and dex.<exchange>.<setting>

/** Admin > Settings: every tweakable value (table `settings`), grouped. Only changed values are sent; Reset returns a value to its default. */
export function createSettings() {
  const host = h('div');
  const opened = new Set();                 // groups the user unfolded: kept across the reloads a save causes
  const fold = title => ({open: opened.has(title), onToggle: o => o ? opened.add(title) : opened.delete(title)});
  const el = h('section', {}, h('h1', {text: 'Settings'}),
    Note('Values are stored in the database. Changes apply immediately: the backend reads them on every use and open pages reload them when they are saved.'), host);
  async function load() {
    const all = await api.settings.list(), groups = new Map();
    all.filter(s => !EXCHANGE_KEY.test(s.key)).forEach(s => groups.set(s.group, [...(groups.get(s.group) ?? []), s]));       // limits of one exchange are edited on Admin > Exchanges
    render(host, [...groups].map(([name, rows]) => SettingsCard({title: name, rows, reload: load, collapsible: fold(name)})));
  }

  return {
    id: 'settings', label: 'Settings', el,
    show() { load().catch(e => toast(e.message, 'bad')); },
    hide() {},
  };
}
