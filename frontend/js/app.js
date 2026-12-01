import { Button } from './components/button.js';
import { api } from './api/index.js';
import { Sidebar } from './components/sidebar.js';
import { h } from './core/dom.js';
import { loadSettings } from './core/settings.js';
import { chooseUser, session } from './core/session.js';
import { createAdminPage } from './pages/admin/index.js';
import { createArbitragePage } from './pages/arbitrage/index.js';
import { createReportsPage } from './pages/reports/index.js';

/** Old URLs still work: #dashboard, #credentials, #arbitrage/users ... open the view in the page it lives in now. */
const LEGACY = {dashboard: ['arbitrage', 'dashboard'], watchlist: ['arbitrage', 'watchlist'], history: ['arbitrage', 'history'], pairs: ['arbitrage', 'pairs'], live: ['arbitrage', 'live'],
  exchanges: ['admin', 'exchanges'], users: ['admin', 'users'], credentials: ['admin', 'accounts']};
const MOVED_TO_ADMIN = new Set(['users', 'exchanges', 'accounts']);

const NAV = [
  {id: 'arbitrage', label: 'Arbitrage', icon: '⇄', href: '#arbitrage'},
  {id: 'reports', label: 'Reports', icon: '▤', href: '#reports'},
  {id: 'admin', label: 'Admin', icon: '⚙', href: '#admin'},
];

export async function startApp(root = document.body) {
  await loadSettings();
  const version = await api.info().then(i => i.version, () => null);          // image version baked in at docker build time ('dev' outside docker)
  await chooseUser();

  const pages = {arbitrage: createArbitragePage(), reports: createReportsPage(), admin: createAdminPage()};
  const userName = h('b', {text: '–'});
  const switchUser = Button({label: 'Switch user', variant: 'secondary', size: 'sm', onClick: () => chooseUser(true)});
  const sidebar = Sidebar({brand: 'trade-hydra', subtitle: version ? (/^\d/.test(version) ? `v${version}` : version) : '', items: NAV, footer: ['Active user', h('br'), userName, h('div', {class: 'sidebar__switch'}, switchUser)]});
  const main = h('main', {}, Object.values(pages).map(p => p.el));
  root.append(sidebar.el, main);

  let current = null;
  async function route() {
    await loadSettings();                                         // settings changed in another tab apply from the next navigation on
    const [first, second] = (location.hash || '').replace(/^#\/?/, '').split('/');
    const legacy = LEGACY[first] ?? (first === 'arbitrage' && MOVED_TO_ADMIN.has(second) ? ['admin', second] : null);
    const id = legacy ? legacy[0] : pages[first] ? first : 'arbitrage', sub = legacy ? legacy[1] : second;
    if (current && current !== id) pages[current].hide();
    current = id; sidebar.setActive(id);
    Object.entries(pages).forEach(([k, p]) => { p.el.hidden = k !== id; });
    pages[id].show(sub);
  }

  let shownUser = session.activeId;
  session.onChange(() => {
    userName.textContent = session.user ? `${session.user.username} (id ${session.user.id})` : session.users.length ? '–' : 'none';
    if (session.activeId !== shownUser) { shownUser = session.activeId; route(); }          // another user: every view reloads for them
  });
  userName.textContent = session.user ? `${session.user.username} (id ${session.user.id})` : 'none';
  window.addEventListener('hashchange', route);
  route();
}
