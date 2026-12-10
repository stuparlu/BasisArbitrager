import { api } from '../../../api/index.js';
import { S } from '../../../common/literals/index.js';
import { Note } from '../../../components/primitives/card.js';
import { SettingsCard } from '../../../components/display/settings-card.js';
import { toast } from '../../../components/feedback/toast.js';
import { h, render } from '../../../core/dom/build.js';
import { View } from '../../../core/view/view.js';
import {RouteLiterals} from '../../../common/literals/routes/RouteLiterals.js';

const EXCHANGE_KEY = /^(sched|dex)\.[a-z0-9_]+\./;      // sched.<exchange>.<limit> and dex.<exchange>.<setting>

/** Admin > Settings: every tweakable value (table `settings`), grouped. Only changed values are sent; Reset returns a value to its default. */
export class SettingsView extends View {
  constructor() {
    super({id: RouteLiterals.VIEWS.admin.settings, label: S.titles.nav.tabs.admin.settings});
  const host = h('div');
  const opened = new Set();                 // groups the user unfolded: kept across the reloads a save causes
  const fold = title => ({open: opened.has(title), onToggle: o => o ? opened.add(title) : opened.delete(title)});
  const el = h('section', {}, h('h1', {text: S.titles.nav.tabs.admin.settings}),
    Note(S.notes.admin.settings.note.intro), host);
  async function load() {
    const all = await api.settings.list(), groups = new Map();
    all.filter(s => !EXCHANGE_KEY.test(s.key)).forEach(s => groups.set(s.group, [...(groups.get(s.group) ?? []), s]));       // limits of one exchange are edited on Admin > Exchanges
    render(host, [...groups].map(([name, rows]) => SettingsCard({title: name, rows, reload: load, collapsible: fold(name)})));
  }

    this.el = el;
    this.onShow = () => { load().catch(e => toast(e.message, 'bad')); };
  }
}
